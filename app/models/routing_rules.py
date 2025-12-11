"""
Routing rules model for automatic ticket assignment.
"""

from typing import Optional

from sqlalchemy import String, Integer, Boolean, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class RoutingRule(Base, TimestampMixin):
    """
    Rules for automatic ticket routing/assignment.

    Rules are evaluated in order of priority (lower number = higher priority).
    First matching rule wins.
    """

    __tablename__ = "routing_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Rule identification
    name: Mapped[str] = mapped_column(String(255), unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Rule priority (lower = higher priority)
    priority: Mapped[int] = mapped_column(Integer, default=100, index=True)

    # Matching conditions (JSON structure for flexibility)
    # Example: {"category_id": 5, "priority": [4, 5], "keywords": ["urgente", "critico"]}
    conditions: Mapped[dict] = mapped_column(JSON, default=dict)

    # Assignment targets
    assign_to_user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    assign_to_group_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Additional actions
    set_priority: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    set_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    add_watchers: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    # Notification settings
    notify_teams_channel: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Rule status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<RoutingRule {self.name} priority={self.priority}>"


class CategoryGroupMapping(Base, TimestampMixin):
    """
    Simple mapping between GLPI categories and support groups.
    Used as a fallback when no routing rule matches.
    """

    __tablename__ = "category_group_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # GLPI category
    glpi_category_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    glpi_category_name: Mapped[str] = mapped_column(String(255))

    # Default assignment
    default_group_id: Mapped[int] = mapped_column(Integer)
    default_group_name: Mapped[str] = mapped_column(String(255))

    # Optional default user within the group
    default_user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<CategoryGroupMapping category={self.glpi_category_name}>"
