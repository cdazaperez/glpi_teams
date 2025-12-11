"""
Ticket synchronization tracking model.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Boolean, Text, DateTime, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class TicketSync(Base, TimestampMixin):
    """
    Tracks ticket state for synchronization between GLPI and Teams.

    Used for:
    - Detecting changes in GLPI for notifications
    - Caching ticket data for quick responses in Teams
    - Tracking which messages have been sent
    """

    __tablename__ = "ticket_syncs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # GLPI ticket reference
    glpi_ticket_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)

    # Cached ticket data
    title: Mapped[str] = mapped_column(String(500))
    status: Mapped[int] = mapped_column(Integer)
    status_name: Mapped[str] = mapped_column(String(100))
    priority: Mapped[int] = mapped_column(Integer)
    priority_name: Mapped[str] = mapped_column(String(100))
    category_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    category_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Requester info
    requester_glpi_id: Mapped[int] = mapped_column(Integer, index=True)
    requester_teams_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Assigned agent/group
    assigned_user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    assigned_group_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    assigned_user_teams_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # GLPI timestamps
    glpi_date_creation: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    glpi_date_mod: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    glpi_solve_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    glpi_close_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Followup tracking
    last_followup_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    followup_count: Mapped[int] = mapped_column(Integer, default=0)

    # Teams message references (for updating cards)
    teams_conversation_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    teams_activity_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Notification tracking
    last_notification_sent: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notification_history: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    def __repr__(self) -> str:
        return f"<TicketSync glpi={self.glpi_ticket_id} status={self.status_name}>"


class ActivityLog(Base, TimestampMixin):
    """
    Audit log for actions performed through the Teams integration.
    """

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Action details
    action_type: Mapped[str] = mapped_column(String(50), index=True)
    # Types: ticket_created, ticket_updated, status_changed, comment_added,
    #        ticket_assigned, ticket_closed, notification_sent

    # Actor (who performed the action)
    actor_teams_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    actor_glpi_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    actor_name: Mapped[str] = mapped_column(String(255))
    actor_type: Mapped[str] = mapped_column(String(50))  # user, agent, system

    # Target (what was acted upon)
    glpi_ticket_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)

    # Action data
    action_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Source
    source: Mapped[str] = mapped_column(String(50))  # teams, glpi, n8n, system

    # Result
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<ActivityLog {self.action_type} by {self.actor_name}>"


class ConversationState(Base, TimestampMixin):
    """
    Stores conversation state for multi-turn interactions.
    """

    __tablename__ = "conversation_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Conversation identification
    conversation_id: Mapped[str] = mapped_column(String(500), unique=True, index=True)
    teams_user_id: Mapped[str] = mapped_column(String(255), index=True)

    # State data
    current_dialog: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    dialog_step: Mapped[int] = mapped_column(Integer, default=0)
    state_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Expiration
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return f"<ConversationState {self.conversation_id}>"
