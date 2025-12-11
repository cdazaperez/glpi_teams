"""
Common Pydantic schemas used across the application.
"""

from typing import Any, Generic, Optional, TypeVar, List
from pydantic import BaseModel, Field


T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """Standard API response wrapper."""

    success: bool = True
    message: str = "Operation successful"
    data: Optional[T] = None
    errors: Optional[List[str]] = None


class PaginationParams(BaseModel):
    """Pagination parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        """Calculate offset for database queries."""
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel, Generic[T]):
    """Paginated response wrapper."""

    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages

    @property
    def has_prev(self) -> bool:
        return self.page > 1


class CategoryInfo(BaseModel):
    """GLPI category information."""

    id: int
    name: str
    completename: Optional[str] = None
    parent_id: Optional[int] = None
    level: int = 0


class PriorityInfo(BaseModel):
    """Priority information."""

    id: int
    name: str
    color: Optional[str] = None


class StatusInfo(BaseModel):
    """Status information."""

    id: int
    name: str
    color: Optional[str] = None


class GroupInfo(BaseModel):
    """GLPI group information."""

    id: int
    name: str
    completename: Optional[str] = None


class HealthCheckResponse(BaseModel):
    """Health check response."""

    status: str = "healthy"
    version: str
    glpi_connected: bool
    database_connected: bool
    redis_connected: bool
    bot_registered: bool


class WebhookPayload(BaseModel):
    """Generic webhook payload."""

    event_type: str
    timestamp: str
    data: dict[str, Any]
    source: str = "glpi"


class N8NWebhookPayload(BaseModel):
    """Payload for n8n webhooks."""

    action: str
    ticket_id: Optional[int] = None
    user_teams_id: Optional[str] = None
    data: dict[str, Any] = {}
    metadata: dict[str, Any] = {}
