"""
GLPI REST API Client.

Handles all communication with GLPI's REST API (apirest.php).
Implements session management, authentication, and all ticket operations.
"""

import json
from datetime import datetime
from typing import Any, Optional, List, Dict
from contextlib import asynccontextmanager

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger
from app.schemas.ticket import (
    TicketResponse,
    TicketListItem,
    TicketCreateRequest,
    FollowupResponse,
    GLPITicketRaw,
)
from app.schemas.user import GLPIUserInfo
from app.schemas.common import CategoryInfo, GroupInfo

logger = get_logger(__name__)


class GLPIClientError(Exception):
    """Base exception for GLPI client errors."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class GLPIAuthError(GLPIClientError):
    """Authentication error with GLPI."""
    pass


class GLPINotFoundError(GLPIClientError):
    """Resource not found in GLPI."""
    pass


class GLPIClient:
    """
    Async client for GLPI REST API.

    Usage:
        async with GLPIClient() as client:
            ticket = await client.get_ticket(123)
    """

    # GLPI Status mappings
    STATUS_NAMES = {
        1: "New",
        2: "Processing (assigned)",
        3: "Processing (planned)",
        4: "Pending",
        5: "Solved",
        6: "Closed",
    }

    PRIORITY_NAMES = {
        1: "Very low",
        2: "Low",
        3: "Medium",
        4: "High",
        5: "Very high",
        6: "Major",
    }

    URGENCY_NAMES = {
        1: "Very low",
        2: "Low",
        3: "Medium",
        4: "High",
        5: "Very high",
    }

    TYPE_NAMES = {
        1: "Incident",
        2: "Request",
    }

    def __init__(
        self,
        base_url: Optional[str] = None,
        app_token: Optional[str] = None,
        user_token: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self.base_url = (base_url or settings.glpi_api_url).rstrip("/")
        self.api_url = f"{self.base_url}/apirest.php"
        self.app_token = app_token or settings.glpi_app_token
        self.user_token = user_token or settings.glpi_user_token
        self.username = username or settings.glpi_username
        self.password = password or settings.glpi_password

        self.session_token: Optional[str] = None
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "GLPIClient":
        """Initialize client and start session."""
        self._client = httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
        )
        await self._init_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Close session and client."""
        if self.session_token:
            await self._kill_session()
        if self._client:
            await self._client.aclose()

    def _get_headers(self, with_session: bool = True) -> Dict[str, str]:
        """Get headers for API requests."""
        headers = {
            "Content-Type": "application/json",
            "App-Token": self.app_token,
        }
        if with_session and self.session_token:
            headers["Session-Token"] = self.session_token
        return headers

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _init_session(self) -> None:
        """Initialize GLPI session using user_token or username/password."""
        import base64

        headers = self._get_headers(with_session=False)

        if self.user_token:
            # Authentication with user_token
            headers["Authorization"] = f"user_token {self.user_token}"
        elif self.username and self.password:
            # Authentication with username/password (Basic Auth)
            credentials = f"{self.username}:{self.password}"
            encoded = base64.b64encode(credentials.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        else:
            raise GLPIAuthError("Either user_token or username/password required for authentication")

        response = await self._client.get(
            f"{self.api_url}/initSession",
            headers=headers,
        )

        if response.status_code != 200:
            error_msg = response.text
            logger.error("GLPI session init failed", status=response.status_code, error=error_msg)
            raise GLPIAuthError(f"Failed to initialize GLPI session: {error_msg}")

        data = response.json()
        self.session_token = data.get("session_token")
        logger.info("GLPI session initialized successfully")

    async def _kill_session(self) -> None:
        """Kill GLPI session."""
        try:
            await self._client.get(
                f"{self.api_url}/killSession",
                headers=self._get_headers(),
            )
            logger.info("GLPI session killed")
        except Exception as e:
            logger.warning("Failed to kill GLPI session", error=str(e))

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        json_data: Optional[Dict] = None,
    ) -> Any:
        """Make an API request to GLPI."""
        url = f"{self.api_url}/{endpoint}"

        response = await self._client.request(
            method=method,
            url=url,
            headers=self._get_headers(),
            params=params,
            json=json_data,
        )

        if response.status_code == 401:
            # Try to reinitialize session
            await self._init_session()
            response = await self._client.request(
                method=method,
                url=url,
                headers=self._get_headers(),
                params=params,
                json=json_data,
            )

        if response.status_code == 404:
            raise GLPINotFoundError(f"Resource not found: {endpoint}")

        if response.status_code >= 400:
            error_msg = response.text
            logger.error(
                "GLPI API error",
                endpoint=endpoint,
                status=response.status_code,
                error=error_msg,
            )
            raise GLPIClientError(error_msg, response.status_code)

        # Handle empty responses
        if response.status_code == 204 or not response.text:
            return None

        return response.json()

    # ============================================
    # Ticket Operations
    # ============================================

    async def create_ticket(
        self,
        name: str,
        content: str,
        requester_id: int,
        category_id: Optional[int] = None,
        urgency: int = 3,
        priority: Optional[int] = None,
        ticket_type: int = 1,
        assigned_user_id: Optional[int] = None,
        assigned_group_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Create a new ticket in GLPI.

        Args:
            name: Ticket title
            content: Ticket description
            requester_id: GLPI user ID of the requester
            category_id: ITIL category ID
            urgency: Urgency level (1-5)
            priority: Priority level (1-6, calculated if not provided)
            ticket_type: 1 = Incident, 2 = Request
            assigned_user_id: User to assign the ticket to
            assigned_group_id: Group to assign the ticket to

        Returns:
            Created ticket data including ID
        """
        ticket_data = {
            "input": {
                "name": name,
                "content": content,
                "urgency": urgency,
                "type": ticket_type,
                "_users_id_requester": requester_id,
            }
        }

        if category_id:
            ticket_data["input"]["itilcategories_id"] = category_id
        if priority:
            ticket_data["input"]["priority"] = priority
        if assigned_user_id:
            ticket_data["input"]["_users_id_assign"] = assigned_user_id
        if assigned_group_id:
            ticket_data["input"]["_groups_id_assign"] = assigned_group_id

        result = await self._request("POST", "Ticket", json_data=ticket_data)
        ticket_id = result.get("id")

        logger.info(
            "Ticket created",
            ticket_id=ticket_id,
            requester_id=requester_id,
        )

        # Fetch and return full ticket data
        return await self.get_ticket(ticket_id)

    async def get_ticket(self, ticket_id: int) -> Dict[str, Any]:
        """
        Get ticket details by ID.

        Args:
            ticket_id: GLPI ticket ID

        Returns:
            Full ticket data with users and groups
        """
        # Get base ticket data
        ticket = await self._request(
            "GET",
            f"Ticket/{ticket_id}",
            params={"expand_dropdowns": "true"},
        )

        # Get ticket users (requesters, assigned, observers)
        users = await self._request(
            "GET",
            f"Ticket/{ticket_id}/Ticket_User",
        )

        # Get ticket groups
        groups = await self._request(
            "GET",
            f"Ticket/{ticket_id}/Group_Ticket",
        )

        # Process and structure the response
        return self._process_ticket_response(ticket, users, groups)

    async def get_tickets_by_user(
        self,
        user_id: int,
        status: Optional[List[int]] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Get tickets where user is requester.

        Args:
            user_id: GLPI user ID
            status: Filter by status codes (default: open tickets)
            limit: Maximum number of results
            offset: Pagination offset

        Returns:
            List of tickets
        """
        criteria = [
            {
                "link": "AND",
                "field": 4,  # Requester field
                "searchtype": "equals",
                "value": user_id,
            }
        ]

        if status:
            for i, s in enumerate(status):
                criteria.append({
                    "link": "OR" if i > 0 else "AND",
                    "field": 12,  # Status field
                    "searchtype": "equals",
                    "value": s,
                })
        else:
            # Default: not closed
            criteria.append({
                "link": "AND",
                "field": 12,
                "searchtype": "notequals",
                "value": 6,  # Not closed
            })

        return await self._search_tickets(criteria, limit, offset)

    async def get_tickets_assigned_to_user(
        self,
        user_id: int,
        status: Optional[List[int]] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Get tickets assigned to a specific user (agent).

        Args:
            user_id: GLPI user ID of the agent
            status: Filter by status codes
            limit: Maximum number of results
            offset: Pagination offset

        Returns:
            List of assigned tickets
        """
        criteria = [
            {
                "link": "AND",
                "field": 5,  # Technician field
                "searchtype": "equals",
                "value": user_id,
            }
        ]

        if status:
            for i, s in enumerate(status):
                criteria.append({
                    "link": "OR" if i > 0 else "AND",
                    "field": 12,
                    "searchtype": "equals",
                    "value": s,
                })
        else:
            criteria.append({
                "link": "AND",
                "field": 12,
                "searchtype": "notequals",
                "value": 6,
            })

        return await self._search_tickets(criteria, limit, offset)

    async def get_tickets_assigned_to_group(
        self,
        group_id: int,
        status: Optional[List[int]] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Get tickets assigned to a specific group.
        """
        criteria = [
            {
                "link": "AND",
                "field": 8,  # Group assigned field
                "searchtype": "equals",
                "value": group_id,
            }
        ]

        if status:
            for i, s in enumerate(status):
                criteria.append({
                    "link": "OR" if i > 0 else "AND",
                    "field": 12,
                    "searchtype": "equals",
                    "value": s,
                })

        return await self._search_tickets(criteria, limit, offset)

    async def _search_tickets(
        self,
        criteria: List[Dict],
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Search tickets using GLPI search API.
        """
        params = {
            "criteria": json.dumps(criteria),
            "forcedisplay[0]": 1,   # ID
            "forcedisplay[1]": 2,   # Name
            "forcedisplay[2]": 12,  # Status
            "forcedisplay[3]": 3,   # Priority
            "forcedisplay[4]": 15,  # Date creation
            "forcedisplay[5]": 19,  # Date mod
            "forcedisplay[6]": 7,   # Category
            "forcedisplay[7]": 4,   # Requester
            "forcedisplay[8]": 5,   # Technician
            "range": f"{offset}-{offset + limit - 1}",
        }

        result = await self._request("GET", "search/Ticket", params=params)

        if not result or "data" not in result:
            return []

        tickets = []
        for item in result["data"]:
            tickets.append({
                "id": item.get("1"),
                "name": item.get("2"),
                "status": item.get("12"),
                "status_name": self.STATUS_NAMES.get(item.get("12"), "Unknown"),
                "priority": item.get("3"),
                "priority_name": self.PRIORITY_NAMES.get(item.get("3"), "Unknown"),
                "date_creation": item.get("15"),
                "date_mod": item.get("19"),
                "category_name": item.get("7"),
                "requester_name": item.get("4"),
                "assigned_name": item.get("5"),
            })

        return tickets

    async def update_ticket(
        self,
        ticket_id: int,
        status: Optional[int] = None,
        priority: Optional[int] = None,
        urgency: Optional[int] = None,
        assigned_user_id: Optional[int] = None,
        assigned_group_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Update ticket fields.

        Args:
            ticket_id: GLPI ticket ID
            status: New status
            priority: New priority
            urgency: New urgency
            assigned_user_id: New assigned user
            assigned_group_id: New assigned group

        Returns:
            Updated ticket data
        """
        update_data = {"input": {"id": ticket_id}}

        if status is not None:
            update_data["input"]["status"] = status
        if priority is not None:
            update_data["input"]["priority"] = priority
        if urgency is not None:
            update_data["input"]["urgency"] = urgency

        await self._request("PUT", "Ticket", json_data=update_data)

        # Handle assignment changes separately
        if assigned_user_id is not None:
            await self._assign_user_to_ticket(ticket_id, assigned_user_id)
        if assigned_group_id is not None:
            await self._assign_group_to_ticket(ticket_id, assigned_group_id)

        logger.info("Ticket updated", ticket_id=ticket_id)
        return await self.get_ticket(ticket_id)

    async def _assign_user_to_ticket(self, ticket_id: int, user_id: int) -> None:
        """Assign a user to a ticket."""
        # First, check existing assignments
        users = await self._request("GET", f"Ticket/{ticket_id}/Ticket_User")

        # Remove existing technician assignments
        for user in users:
            if user.get("type") == 2:  # Type 2 = Technician
                await self._request(
                    "DELETE",
                    f"Ticket_User/{user['id']}",
                )

        # Add new assignment
        await self._request(
            "POST",
            "Ticket_User",
            json_data={
                "input": {
                    "tickets_id": ticket_id,
                    "users_id": user_id,
                    "type": 2,  # Technician
                }
            },
        )

    async def _assign_group_to_ticket(self, ticket_id: int, group_id: int) -> None:
        """Assign a group to a ticket."""
        # Check existing assignments
        groups = await self._request("GET", f"Ticket/{ticket_id}/Group_Ticket")

        # Remove existing assigned groups
        for group in groups:
            if group.get("type") == 2:  # Type 2 = Assigned
                await self._request(
                    "DELETE",
                    f"Group_Ticket/{group['id']}",
                )

        # Add new assignment
        await self._request(
            "POST",
            "Group_Ticket",
            json_data={
                "input": {
                    "tickets_id": ticket_id,
                    "groups_id": group_id,
                    "type": 2,  # Assigned
                }
            },
        )

    async def add_followup(
        self,
        ticket_id: int,
        content: str,
        is_private: bool = False,
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Add a followup/comment to a ticket.

        Args:
            ticket_id: GLPI ticket ID
            content: Comment content
            is_private: Whether the comment is private (only for technicians)
            user_id: User ID adding the comment

        Returns:
            Created followup data
        """
        followup_data = {
            "input": {
                "items_id": ticket_id,
                "itemtype": "Ticket",
                "content": content,
                "is_private": 1 if is_private else 0,
            }
        }

        if user_id:
            followup_data["input"]["users_id"] = user_id

        result = await self._request("POST", "ITILFollowup", json_data=followup_data)

        logger.info(
            "Followup added",
            ticket_id=ticket_id,
            followup_id=result.get("id"),
        )

        return result

    async def get_ticket_followups(
        self,
        ticket_id: int,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Get followups for a ticket.
        """
        params = {
            "criteria[0][field]": "items_id",
            "criteria[0][searchtype]": "equals",
            "criteria[0][value]": ticket_id,
            "criteria[1][link]": "AND",
            "criteria[1][field]": "itemtype",
            "criteria[1][searchtype]": "equals",
            "criteria[1][value]": "Ticket",
            "range": f"0-{limit-1}",
            "sort": "date",
            "order": "DESC",
        }

        result = await self._request("GET", "ITILFollowup", params=params)

        if not result:
            return []

        followups = []
        for item in result:
            followups.append({
                "id": item.get("id"),
                "content": item.get("content"),
                "date": item.get("date"),
                "user_id": item.get("users_id"),
                "is_private": item.get("is_private") == 1,
            })

        return followups

    async def close_ticket(
        self,
        ticket_id: int,
        solution: str,
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Close a ticket with a solution.

        Args:
            ticket_id: GLPI ticket ID
            solution: Solution text
            user_id: User closing the ticket

        Returns:
            Updated ticket data
        """
        # Add solution
        solution_data = {
            "input": {
                "items_id": ticket_id,
                "itemtype": "Ticket",
                "content": solution,
            }
        }

        if user_id:
            solution_data["input"]["users_id"] = user_id

        await self._request("POST", "ITILSolution", json_data=solution_data)

        # Update status to solved
        await self.update_ticket(ticket_id, status=5)

        logger.info("Ticket closed", ticket_id=ticket_id)
        return await self.get_ticket(ticket_id)

    # ============================================
    # User Operations
    # ============================================

    async def get_user(self, user_id: int) -> Dict[str, Any]:
        """Get user by ID."""
        return await self._request("GET", f"User/{user_id}")

    async def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """
        Find user by email address.
        """
        params = {
            "criteria[0][field]": "email",
            "criteria[0][searchtype]": "equals",
            "criteria[0][value]": email,
        }

        result = await self._request("GET", "User", params=params)

        if result and len(result) > 0:
            return result[0]
        return None

    async def get_user_groups(self, user_id: int) -> List[Dict[str, Any]]:
        """Get groups a user belongs to."""
        result = await self._request("GET", f"User/{user_id}/Group_User")
        return result if result else []

    # ============================================
    # Catalog Operations
    # ============================================

    async def get_categories(
        self,
        parent_id: Optional[int] = None,
        active_only: bool = True,
    ) -> List[CategoryInfo]:
        """
        Get ITIL categories.
        """
        params = {}
        if parent_id is not None:
            params["searchText[itilcategories_id]"] = str(parent_id)

        result = await self._request("GET", "ITILCategory", params=params)

        if not result:
            return []

        categories = []
        for item in result:
            if active_only and not item.get("is_active", True):
                continue
            categories.append(CategoryInfo(
                id=item["id"],
                name=item.get("name", ""),
                completename=item.get("completename"),
                parent_id=item.get("itilcategories_id"),
                level=item.get("level", 0),
            ))

        return categories

    async def get_groups(self, tech_only: bool = False) -> List[GroupInfo]:
        """
        Get groups from GLPI.
        """
        params = {}
        if tech_only:
            params["searchText[is_assign]"] = "1"

        result = await self._request("GET", "Group", params=params)

        if not result:
            return []

        return [
            GroupInfo(
                id=item["id"],
                name=item.get("name", ""),
                completename=item.get("completename"),
            )
            for item in result
        ]

    # ============================================
    # Changed Tickets (for polling)
    # ============================================

    async def get_recently_modified_tickets(
        self,
        since: datetime,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Get tickets modified since a specific date.
        Used for polling mechanism to detect changes.
        """
        since_str = since.strftime("%Y-%m-%d %H:%M:%S")

        criteria = [
            {
                "link": "AND",
                "field": 19,  # Date mod
                "searchtype": "morethan",
                "value": since_str,
            }
        ]

        return await self._search_tickets(criteria, limit, 0)

    # ============================================
    # Helper Methods
    # ============================================

    def _process_ticket_response(
        self,
        ticket: Dict,
        users: List[Dict],
        groups: List[Dict],
    ) -> Dict[str, Any]:
        """Process raw ticket data into structured response."""
        requesters = []
        assigned_users = []
        observers = []

        for user in (users or []):
            user_info = {
                "id": user.get("users_id"),
                "name": user.get("users_id_name", "Unknown"),
                "type": "requester" if user.get("type") == 1 else
                        "assigned" if user.get("type") == 2 else "observer",
            }
            if user.get("type") == 1:
                requesters.append(user_info)
            elif user.get("type") == 2:
                assigned_users.append(user_info)
            else:
                observers.append(user_info)

        assigned_groups = []
        for group in (groups or []):
            if group.get("type") == 2:  # Assigned
                assigned_groups.append({
                    "id": group.get("groups_id"),
                    "name": group.get("groups_id_name", "Unknown"),
                    "type": "assigned",
                })

        return {
            "id": ticket["id"],
            "name": ticket.get("name", ""),
            "content": ticket.get("content", ""),
            "status": ticket.get("status"),
            "status_name": self.STATUS_NAMES.get(ticket.get("status"), "Unknown"),
            "priority": ticket.get("priority"),
            "priority_name": self.PRIORITY_NAMES.get(ticket.get("priority"), "Unknown"),
            "urgency": ticket.get("urgency"),
            "urgency_name": self.URGENCY_NAMES.get(ticket.get("urgency"), "Unknown"),
            "type": ticket.get("type"),
            "type_name": self.TYPE_NAMES.get(ticket.get("type"), "Unknown"),
            "category_id": ticket.get("itilcategories_id"),
            "category_name": ticket.get("itilcategories_id_name"),
            "date_creation": ticket.get("date_creation"),
            "date_mod": ticket.get("date_mod"),
            "time_to_resolve": ticket.get("time_to_resolve"),
            "solve_date": ticket.get("solvedate"),
            "close_date": ticket.get("closedate"),
            "location_id": ticket.get("locations_id"),
            "location_name": ticket.get("locations_id_name"),
            "requesters": requesters,
            "assigned_users": assigned_users,
            "assigned_groups": assigned_groups,
            "observers": observers,
        }


# Factory function for dependency injection
async def get_glpi_client() -> GLPIClient:
    """Get GLPI client instance."""
    client = GLPIClient()
    await client.__aenter__()
    return client
