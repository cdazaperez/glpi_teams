"""
Ticket service - Core business logic for ticket operations.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.core.logging import get_logger
from app.glpi import GLPIClient, GLPINotFoundError
from app.models import TicketSync, ActivityLog, UserMapping
from app.schemas import (
    TicketCreateRequest,
    TicketResponse,
    TicketListItem,
    TicketCreatedResponse,
    FollowupCreateRequest,
)
from app.services.routing_service import RoutingService
from app.services.user_service import UserService

logger = get_logger(__name__)


class TicketService:
    """
    Service for managing tickets.

    Orchestrates between GLPI API, local database, and routing rules.
    """

    def __init__(
        self,
        db: AsyncSession,
        glpi_client: GLPIClient,
        routing_service: Optional[RoutingService] = None,
        user_service: Optional[UserService] = None,
    ):
        self.db = db
        self.glpi = glpi_client
        self.routing = routing_service or RoutingService(db)
        self.user_service = user_service or UserService(db, glpi_client)

    async def create_ticket_from_teams(
        self,
        request: TicketCreateRequest,
        teams_user_id: str,
        teams_conversation_id: Optional[str] = None,
    ) -> TicketCreatedResponse:
        """
        Create a ticket from Teams interaction.

        Flow:
        1. Resolve Teams user to GLPI user
        2. Apply routing rules for assignment
        3. Create ticket in GLPI
        4. Store sync record locally
        5. Log activity
        6. Return response for Teams

        Args:
            request: Ticket creation data
            teams_user_id: Teams user ID
            teams_conversation_id: Teams conversation reference

        Returns:
            Created ticket response
        """
        # 1. Resolve user
        user_mapping = await self.user_service.get_or_create_mapping(
            teams_user_id=teams_user_id,
            email=request.requester_email,
        )

        if not user_mapping:
            raise ValueError(f"Could not resolve user for Teams ID: {teams_user_id}")

        # 2. Apply routing rules
        assignment = await self.routing.get_assignment(
            category_id=request.category_id,
            priority=request.priority,
            title=request.title,
            content=request.description,
        )

        # 3. Create ticket in GLPI
        ticket_data = await self.glpi.create_ticket(
            name=request.title,
            content=request.description,
            requester_id=user_mapping.glpi_user_id,
            category_id=request.category_id,
            urgency=request.urgency,
            priority=assignment.get("priority") or request.priority,
            ticket_type=request.type,
            assigned_user_id=assignment.get("user_id"),
            assigned_group_id=assignment.get("group_id"),
        )

        # 4. Store sync record
        sync_record = await self._create_sync_record(
            ticket_data=ticket_data,
            user_mapping=user_mapping,
            teams_conversation_id=teams_conversation_id,
        )

        # 5. Log activity
        await self._log_activity(
            action_type="ticket_created",
            actor_teams_id=teams_user_id,
            actor_glpi_id=user_mapping.glpi_user_id,
            actor_name=user_mapping.teams_display_name,
            actor_type="user",
            ticket_id=ticket_data["id"],
            action_data={"source": "teams", "category_id": request.category_id},
        )

        # 6. Build response
        assigned_user = None
        assigned_group = None

        if ticket_data.get("assigned_users"):
            assigned_user = ticket_data["assigned_users"][0].get("name")
        if ticket_data.get("assigned_groups"):
            assigned_group = ticket_data["assigned_groups"][0].get("name")

        logger.info(
            "Ticket created from Teams",
            ticket_id=ticket_data["id"],
            teams_user=teams_user_id,
            assigned_user=assigned_user,
            assigned_group=assigned_group,
        )

        return TicketCreatedResponse(
            id=ticket_data["id"],
            name=ticket_data["name"],
            status=ticket_data["status"],
            status_name=ticket_data["status_name"],
            assigned_user=assigned_user,
            assigned_group=assigned_group,
            message=f"Ticket #{ticket_data['id']} created successfully",
        )

    async def get_ticket(
        self,
        ticket_id: int,
        teams_user_id: Optional[str] = None,
    ) -> TicketResponse:
        """
        Get ticket details.

        Args:
            ticket_id: GLPI ticket ID
            teams_user_id: Optional Teams user ID for access control

        Returns:
            Ticket response
        """
        ticket_data = await self.glpi.get_ticket(ticket_id)

        # Update local sync if exists
        await self._update_sync_from_glpi(ticket_data)

        return TicketResponse(**ticket_data)

    async def get_user_tickets(
        self,
        teams_user_id: str,
        status: Optional[List[int]] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> List[TicketListItem]:
        """
        Get tickets for a user (requester).

        Args:
            teams_user_id: Teams user ID
            status: Filter by status codes
            page: Page number
            page_size: Items per page

        Returns:
            List of tickets
        """
        user_mapping = await self.user_service.get_mapping_by_teams_id(teams_user_id)

        if not user_mapping:
            return []

        offset = (page - 1) * page_size
        tickets = await self.glpi.get_tickets_by_user(
            user_id=user_mapping.glpi_user_id,
            status=status,
            limit=page_size,
            offset=offset,
        )

        return [TicketListItem(**t) for t in tickets]

    async def get_agent_tickets(
        self,
        teams_user_id: str,
        status: Optional[List[int]] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> List[TicketListItem]:
        """
        Get tickets assigned to an agent.

        Args:
            teams_user_id: Teams user ID of the agent
            status: Filter by status codes
            page: Page number
            page_size: Items per page

        Returns:
            List of assigned tickets
        """
        user_mapping = await self.user_service.get_mapping_by_teams_id(teams_user_id)

        if not user_mapping or not user_mapping.is_agent:
            return []

        offset = (page - 1) * page_size
        tickets = await self.glpi.get_tickets_assigned_to_user(
            user_id=user_mapping.glpi_user_id,
            status=status,
            limit=page_size,
            offset=offset,
        )

        return [TicketListItem(**t) for t in tickets]

    async def update_ticket_status(
        self,
        ticket_id: int,
        new_status: int,
        teams_user_id: str,
        comment: Optional[str] = None,
        solution: Optional[str] = None,
    ) -> TicketResponse:
        """
        Update ticket status.

        Args:
            ticket_id: GLPI ticket ID
            new_status: New status code
            teams_user_id: Teams user making the change
            comment: Optional comment for the status change
            solution: Solution text (required when closing)

        Returns:
            Updated ticket
        """
        user_mapping = await self.user_service.get_mapping_by_teams_id(teams_user_id)

        if not user_mapping:
            raise ValueError("User not found")

        # Handle ticket closure
        if new_status in [5, 6]:  # Solved or Closed
            if not solution:
                raise ValueError("Solution is required to close a ticket")

            ticket_data = await self.glpi.close_ticket(
                ticket_id=ticket_id,
                solution=solution,
                user_id=user_mapping.glpi_user_id,
            )
        else:
            # Regular status update
            ticket_data = await self.glpi.update_ticket(
                ticket_id=ticket_id,
                status=new_status,
            )

            # Add comment if provided
            if comment:
                await self.glpi.add_followup(
                    ticket_id=ticket_id,
                    content=f"[Status changed via Teams]\n\n{comment}",
                    user_id=user_mapping.glpi_user_id,
                )

        # Log activity
        await self._log_activity(
            action_type="status_changed",
            actor_teams_id=teams_user_id,
            actor_glpi_id=user_mapping.glpi_user_id,
            actor_name=user_mapping.teams_display_name,
            actor_type="agent" if user_mapping.is_agent else "user",
            ticket_id=ticket_id,
            action_data={"new_status": new_status, "source": "teams"},
        )

        # Update sync
        await self._update_sync_from_glpi(ticket_data)

        return TicketResponse(**ticket_data)

    async def add_comment(
        self,
        request: FollowupCreateRequest,
        teams_user_id: str,
    ) -> Dict[str, Any]:
        """
        Add a comment/followup to a ticket.

        Args:
            request: Followup data
            teams_user_id: Teams user adding the comment

        Returns:
            Created followup data
        """
        user_mapping = await self.user_service.get_mapping_by_teams_id(teams_user_id)

        if not user_mapping:
            raise ValueError("User not found")

        # Prefix content with Teams indicator
        content = f"[Comment from Teams - {user_mapping.teams_display_name}]\n\n{request.content}"

        followup = await self.glpi.add_followup(
            ticket_id=request.ticket_id,
            content=content,
            is_private=request.is_private,
            user_id=user_mapping.glpi_user_id,
        )

        # Log activity
        await self._log_activity(
            action_type="comment_added",
            actor_teams_id=teams_user_id,
            actor_glpi_id=user_mapping.glpi_user_id,
            actor_name=user_mapping.teams_display_name,
            actor_type="agent" if user_mapping.is_agent else "user",
            ticket_id=request.ticket_id,
            action_data={"followup_id": followup.get("id"), "source": "teams"},
        )

        # Update sync
        stmt = select(TicketSync).where(TicketSync.glpi_ticket_id == request.ticket_id)
        result = await self.db.execute(stmt)
        sync = result.scalar_one_or_none()

        if sync:
            sync.last_followup_id = followup.get("id")
            sync.followup_count += 1
            await self.db.commit()

        return followup

    async def get_ticket_history(
        self,
        ticket_id: int,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Get ticket followup history.

        Args:
            ticket_id: GLPI ticket ID
            limit: Maximum followups to return

        Returns:
            List of followups
        """
        return await self.glpi.get_ticket_followups(ticket_id, limit)

    # ============================================
    # Private Helper Methods
    # ============================================

    async def _create_sync_record(
        self,
        ticket_data: Dict[str, Any],
        user_mapping: UserMapping,
        teams_conversation_id: Optional[str] = None,
    ) -> TicketSync:
        """Create local sync record for a ticket."""
        sync = TicketSync(
            glpi_ticket_id=ticket_data["id"],
            title=ticket_data["name"],
            status=ticket_data["status"],
            status_name=ticket_data["status_name"],
            priority=ticket_data["priority"],
            priority_name=ticket_data["priority_name"],
            category_id=ticket_data.get("category_id"),
            category_name=ticket_data.get("category_name"),
            requester_glpi_id=user_mapping.glpi_user_id,
            requester_teams_id=user_mapping.teams_user_id,
            glpi_date_creation=datetime.fromisoformat(
                ticket_data["date_creation"].replace("Z", "+00:00")
            ) if ticket_data.get("date_creation") else datetime.utcnow(),
            glpi_date_mod=datetime.fromisoformat(
                ticket_data["date_mod"].replace("Z", "+00:00")
            ) if ticket_data.get("date_mod") else datetime.utcnow(),
            teams_conversation_id=teams_conversation_id,
        )

        # Set assigned user if present
        if ticket_data.get("assigned_users"):
            sync.assigned_user_id = ticket_data["assigned_users"][0].get("id")

        if ticket_data.get("assigned_groups"):
            sync.assigned_group_id = ticket_data["assigned_groups"][0].get("id")

        self.db.add(sync)
        await self.db.commit()
        await self.db.refresh(sync)

        return sync

    async def _update_sync_from_glpi(self, ticket_data: Dict[str, Any]) -> None:
        """Update local sync record from GLPI data."""
        stmt = select(TicketSync).where(
            TicketSync.glpi_ticket_id == ticket_data["id"]
        )
        result = await self.db.execute(stmt)
        sync = result.scalar_one_or_none()

        if sync:
            sync.status = ticket_data["status"]
            sync.status_name = ticket_data["status_name"]
            sync.priority = ticket_data["priority"]
            sync.priority_name = ticket_data["priority_name"]

            if ticket_data.get("date_mod"):
                sync.glpi_date_mod = datetime.fromisoformat(
                    ticket_data["date_mod"].replace("Z", "+00:00")
                )

            if ticket_data.get("solve_date"):
                sync.glpi_solve_date = datetime.fromisoformat(
                    ticket_data["solve_date"].replace("Z", "+00:00")
                )

            if ticket_data.get("close_date"):
                sync.glpi_close_date = datetime.fromisoformat(
                    ticket_data["close_date"].replace("Z", "+00:00")
                )

            if ticket_data.get("assigned_users"):
                sync.assigned_user_id = ticket_data["assigned_users"][0].get("id")

            await self.db.commit()

    async def _log_activity(
        self,
        action_type: str,
        actor_teams_id: Optional[str],
        actor_glpi_id: Optional[int],
        actor_name: str,
        actor_type: str,
        ticket_id: Optional[int],
        action_data: Dict[str, Any],
        success: bool = True,
        error_message: Optional[str] = None,
    ) -> None:
        """Log activity to database."""
        log = ActivityLog(
            action_type=action_type,
            actor_teams_id=actor_teams_id,
            actor_glpi_id=actor_glpi_id,
            actor_name=actor_name,
            actor_type=actor_type,
            glpi_ticket_id=ticket_id,
            action_data=action_data,
            source="teams",
            success=success,
            error_message=error_message,
        )

        self.db.add(log)
        await self.db.commit()
