"""
User mapping model for linking Teams users to GLPI users.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Boolean, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class UserMapping(Base, TimestampMixin):
    """
    Maps Microsoft Teams users to GLPI users.

    This allows the system to identify which GLPI user corresponds
    to each Teams user for ticket creation and notifications.
    """

    __tablename__ = "user_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Teams user identifiers
    teams_user_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    teams_tenant_id: Mapped[str] = mapped_column(String(255), index=True)
    teams_user_email: Mapped[str] = mapped_column(String(255), index=True)
    teams_display_name: Mapped[str] = mapped_column(String(255))

    # GLPI user identifiers
    glpi_user_id: Mapped[int] = mapped_column(Integer, index=True)
    glpi_username: Mapped[str] = mapped_column(String(255))
    glpi_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Conversation reference for proactive messaging
    conversation_reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    service_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_agent: Mapped[bool] = mapped_column(Boolean, default=False)

    # Last activity tracking
    last_activity: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return f"<UserMapping teams={self.teams_user_email} glpi={self.glpi_user_id}>"
