"""
Pydantic schemas for user operations.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, EmailStr, ConfigDict


class UserMappingCreate(BaseModel):
    """Schema for creating a user mapping."""

    teams_user_id: str
    teams_tenant_id: str
    teams_user_email: EmailStr
    teams_display_name: str
    glpi_user_id: int
    glpi_username: str
    glpi_email: Optional[str] = None
    is_agent: bool = False


class UserMappingUpdate(BaseModel):
    """Schema for updating a user mapping."""

    glpi_user_id: Optional[int] = None
    glpi_username: Optional[str] = None
    conversation_reference: Optional[str] = None
    service_url: Optional[str] = None
    is_active: Optional[bool] = None
    is_agent: Optional[bool] = None


class UserMappingResponse(BaseModel):
    """Schema for user mapping response."""

    id: int
    teams_user_id: str
    teams_tenant_id: str
    teams_user_email: str
    teams_display_name: str
    glpi_user_id: int
    glpi_username: str
    glpi_email: Optional[str]
    is_active: bool
    is_agent: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GLPIUserInfo(BaseModel):
    """GLPI user information."""

    id: int
    name: str
    realname: Optional[str] = None
    firstname: Optional[str] = None
    email: Optional[str] = None
    is_active: bool = True
    groups: list[int] = []

    @property
    def display_name(self) -> str:
        """Get display name."""
        if self.firstname and self.realname:
            return f"{self.firstname} {self.realname}"
        return self.name


class TeamsUserInfo(BaseModel):
    """Teams user information from Azure AD."""

    id: str
    display_name: str
    email: Optional[str] = None
    tenant_id: str
    user_principal_name: Optional[str] = None


class UserSearchRequest(BaseModel):
    """Schema for searching users."""

    email: Optional[str] = None
    teams_id: Optional[str] = None
    glpi_id: Optional[int] = None
