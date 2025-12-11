"""
Pydantic schemas for ticket operations.
"""

from datetime import datetime
from typing import Optional, List, Any
from enum import IntEnum

from pydantic import BaseModel, Field, ConfigDict


class TicketStatus(IntEnum):
    """GLPI ticket status codes."""
    NEW = 1
    PROCESSING_ASSIGNED = 2
    PROCESSING_PLANNED = 3
    PENDING = 4
    SOLVED = 5
    CLOSED = 6


class TicketPriority(IntEnum):
    """GLPI ticket priority codes."""
    VERY_LOW = 1
    LOW = 2
    MEDIUM = 3
    HIGH = 4
    VERY_HIGH = 5
    MAJOR = 6


class TicketUrgency(IntEnum):
    """GLPI ticket urgency codes."""
    VERY_LOW = 1
    LOW = 2
    MEDIUM = 3
    HIGH = 4
    VERY_HIGH = 5


# ============================================
# Request Schemas
# ============================================

class TicketCreateRequest(BaseModel):
    """Schema for creating a new ticket from Teams."""

    title: str = Field(..., min_length=5, max_length=500, alias="name")
    description: str = Field(..., min_length=10, alias="content")
    category_id: Optional[int] = Field(None, alias="itilcategories_id")
    urgency: int = Field(default=3)
    priority: Optional[int] = None
    type: int = Field(default=1)  # 1 = Incident, 2 = Request

    # Requester info (will be resolved from Teams user)
    requester_email: Optional[str] = None
    requester_teams_id: Optional[str] = None

    # Optional fields
    location_id: Optional[int] = Field(None, alias="locations_id")
    due_date: Optional[datetime] = Field(None, alias="time_to_resolve")

    model_config = ConfigDict(populate_by_name=True)


class TicketUpdateRequest(BaseModel):
    """Schema for updating an existing ticket."""

    status: Optional[int] = None
    priority: Optional[int] = None
    urgency: Optional[int] = None
    assigned_user_id: Optional[int] = Field(None, alias="users_id_assign")
    assigned_group_id: Optional[int] = Field(None, alias="groups_id_assign")

    model_config = ConfigDict(populate_by_name=True)


class TicketStatusChangeRequest(BaseModel):
    """Schema for changing ticket status."""

    ticket_id: int
    new_status: int
    comment: Optional[str] = None
    solution: Optional[str] = None  # Required when closing


class FollowupCreateRequest(BaseModel):
    """Schema for adding a followup/comment to a ticket."""

    ticket_id: int
    content: str = Field(..., min_length=1)
    is_private: bool = Field(default=False)
    source: str = Field(default="teams")


# ============================================
# Response Schemas
# ============================================

class TicketUserInfo(BaseModel):
    """User information in ticket context."""

    id: int
    name: str
    email: Optional[str] = None
    type: str = "requester"  # requester, assigned, observer


class TicketGroupInfo(BaseModel):
    """Group information in ticket context."""

    id: int
    name: str
    type: str = "assigned"


class FollowupResponse(BaseModel):
    """Schema for a ticket followup."""

    id: int
    content: str
    date: datetime
    user_id: int
    user_name: Optional[str] = None
    is_private: bool = False
    source: Optional[str] = None


class TicketResponse(BaseModel):
    """Schema for ticket response."""

    id: int
    name: str
    content: str
    status: int
    status_name: str
    priority: int
    priority_name: str
    urgency: int
    urgency_name: str
    type: int
    type_name: str

    # Category
    category_id: Optional[int] = None
    category_name: Optional[str] = None

    # Dates
    date_creation: datetime
    date_mod: datetime
    time_to_resolve: Optional[datetime] = None
    solve_date: Optional[datetime] = None
    close_date: Optional[datetime] = None

    # Users
    requesters: List[TicketUserInfo] = []
    assigned_users: List[TicketUserInfo] = []
    assigned_groups: List[TicketGroupInfo] = []
    observers: List[TicketUserInfo] = []

    # Additional info
    location_id: Optional[int] = None
    location_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TicketListItem(BaseModel):
    """Schema for ticket list item (compact)."""

    id: int
    name: str
    status: int
    status_name: str
    priority: int
    priority_name: str
    date_creation: datetime
    date_mod: datetime
    category_name: Optional[str] = None
    requester_name: Optional[str] = None
    assigned_name: Optional[str] = None


class TicketListResponse(BaseModel):
    """Schema for paginated ticket list."""

    tickets: List[TicketListItem]
    total: int
    page: int
    page_size: int
    has_more: bool


class TicketCreatedResponse(BaseModel):
    """Response after ticket creation."""

    id: int
    name: str
    status: int
    status_name: str
    assigned_user: Optional[str] = None
    assigned_group: Optional[str] = None
    message: str = "Ticket created successfully"


# ============================================
# GLPI API Response Schemas
# ============================================

class GLPITicketRaw(BaseModel):
    """Raw ticket data from GLPI API."""

    id: int
    name: str
    content: str
    status: int
    priority: int
    urgency: int
    type: int
    itilcategories_id: Optional[int] = None
    locations_id: Optional[int] = None
    date_creation: str
    date_mod: str
    time_to_resolve: Optional[str] = None
    solvedate: Optional[str] = None
    closedate: Optional[str] = None

    model_config = ConfigDict(extra="allow")


class GLPIFollowupRaw(BaseModel):
    """Raw followup data from GLPI API."""

    id: int
    items_id: int
    itemtype: str = "Ticket"
    content: str
    date: str
    users_id: int
    is_private: int = 0

    model_config = ConfigDict(extra="allow")
