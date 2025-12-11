"""
Survey models for satisfaction tracking.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Text, DateTime, Boolean, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class SurveyResponse(Base, TimestampMixin):
    """
    Stores satisfaction survey responses.
    """

    __tablename__ = "survey_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Ticket reference
    ticket_id: Mapped[int] = mapped_column(Integer, index=True)
    ticket_title: Mapped[str] = mapped_column(String(500))

    # User info
    teams_user_id: Mapped[str] = mapped_column(String(255), index=True)
    user_name: Mapped[str] = mapped_column(String(255))
    user_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Agent info
    agent_glpi_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    agent_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Survey response
    rating: Mapped[int] = mapped_column(Integer)  # 1-5 stars
    feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Additional metrics
    resolution_satisfaction: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1-5
    response_time_satisfaction: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1-5
    would_recommend: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    # Metadata
    survey_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    response_time_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<SurveyResponse ticket={self.ticket_id} rating={self.rating}>"


class SurveyConfig(Base, TimestampMixin):
    """
    Survey configuration settings.
    """

    __tablename__ = "survey_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Configuration key
    key: Mapped[str] = mapped_column(String(100), unique=True)
    value: Mapped[str] = mapped_column(Text)

    # Description
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<SurveyConfig {self.key}={self.value}>"


# Default configs
DEFAULT_SURVEY_CONFIGS = {
    "survey_enabled": ("true", "Enable satisfaction surveys"),
    "survey_delay_minutes": ("5", "Minutes to wait after ticket closure before sending survey"),
    "survey_reminder_hours": ("24", "Hours to wait before sending reminder"),
    "max_reminders": ("1", "Maximum number of reminders to send"),
    "survey_expiry_days": ("7", "Days after which survey link expires"),
}
