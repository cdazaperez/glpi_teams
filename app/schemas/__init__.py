"""
Pydantic schemas for request/response validation.
"""

from app.schemas.ticket import (
    TicketStatus,
    TicketPriority,
    TicketUrgency,
    TicketCreateRequest,
    TicketUpdateRequest,
    TicketStatusChangeRequest,
    FollowupCreateRequest,
    TicketResponse,
    TicketListItem,
    TicketListResponse,
    TicketCreatedResponse,
    FollowupResponse,
    GLPITicketRaw,
    GLPIFollowupRaw,
)

from app.schemas.user import (
    UserMappingCreate,
    UserMappingUpdate,
    UserMappingResponse,
    GLPIUserInfo,
    TeamsUserInfo,
    UserSearchRequest,
)

from app.schemas.common import (
    APIResponse,
    PaginationParams,
    PaginatedResponse,
    CategoryInfo,
    PriorityInfo,
    StatusInfo,
    GroupInfo,
    HealthCheckResponse,
    WebhookPayload,
    N8NWebhookPayload,
)

__all__ = [
    # Ticket schemas
    "TicketStatus",
    "TicketPriority",
    "TicketUrgency",
    "TicketCreateRequest",
    "TicketUpdateRequest",
    "TicketStatusChangeRequest",
    "FollowupCreateRequest",
    "TicketResponse",
    "TicketListItem",
    "TicketListResponse",
    "TicketCreatedResponse",
    "FollowupResponse",
    "GLPITicketRaw",
    "GLPIFollowupRaw",
    # User schemas
    "UserMappingCreate",
    "UserMappingUpdate",
    "UserMappingResponse",
    "GLPIUserInfo",
    "TeamsUserInfo",
    "UserSearchRequest",
    # Common schemas
    "APIResponse",
    "PaginationParams",
    "PaginatedResponse",
    "CategoryInfo",
    "PriorityInfo",
    "StatusInfo",
    "GroupInfo",
    "HealthCheckResponse",
    "WebhookPayload",
    "N8NWebhookPayload",
]
