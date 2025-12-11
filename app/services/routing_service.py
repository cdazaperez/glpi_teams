"""
Routing service - Automatic ticket assignment logic.
"""

import re
from typing import Optional, Dict, Any, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.logging import get_logger
from app.models import RoutingRule, CategoryGroupMapping

logger = get_logger(__name__)


class RoutingService:
    """
    Service for determining ticket assignment based on rules.

    Rules are evaluated in priority order (lower number = higher priority).
    First matching rule wins.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self._rules_cache: Optional[List[RoutingRule]] = None

    async def get_assignment(
        self,
        category_id: Optional[int] = None,
        priority: Optional[int] = None,
        title: Optional[str] = None,
        content: Optional[str] = None,
        urgency: Optional[int] = None,
        custom_fields: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Determine ticket assignment based on rules.

        Args:
            category_id: ITIL category ID
            priority: Priority level
            title: Ticket title
            content: Ticket content/description
            urgency: Urgency level
            custom_fields: Additional fields for matching

        Returns:
            Assignment dict with user_id, group_id, priority, etc.
        """
        # Get active rules ordered by priority
        rules = await self._get_active_rules()

        # Evaluate each rule
        for rule in rules:
            if self._matches_conditions(
                rule.conditions,
                category_id=category_id,
                priority=priority,
                title=title,
                content=content,
                urgency=urgency,
                custom_fields=custom_fields,
            ):
                logger.info(
                    "Routing rule matched",
                    rule_name=rule.name,
                    category_id=category_id,
                )

                result = {
                    "rule_name": rule.name,
                    "user_id": rule.assign_to_user_id,
                    "group_id": rule.assign_to_group_id,
                    "priority": rule.set_priority,
                    "status": rule.set_status,
                    "watchers": rule.add_watchers,
                    "notify_channel": rule.notify_teams_channel,
                }

                return {k: v for k, v in result.items() if v is not None}

        # No rule matched - try category default mapping
        if category_id:
            default = await self._get_category_default(category_id)
            if default:
                logger.info(
                    "Using category default assignment",
                    category_id=category_id,
                    group_id=default.default_group_id,
                )
                return {
                    "group_id": default.default_group_id,
                    "user_id": default.default_user_id,
                }

        logger.info("No routing rule matched, using defaults")
        return {}

    async def _get_active_rules(self) -> List[RoutingRule]:
        """Get all active routing rules ordered by priority."""
        if self._rules_cache is not None:
            return self._rules_cache

        stmt = (
            select(RoutingRule)
            .where(RoutingRule.is_active == True)
            .order_by(RoutingRule.priority)
        )
        result = await self.db.execute(stmt)
        rules = result.scalars().all()

        self._rules_cache = list(rules)
        return self._rules_cache

    async def _get_category_default(
        self,
        category_id: int,
    ) -> Optional[CategoryGroupMapping]:
        """Get default assignment for a category."""
        stmt = select(CategoryGroupMapping).where(
            CategoryGroupMapping.glpi_category_id == category_id,
            CategoryGroupMapping.is_active == True,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    def _matches_conditions(
        self,
        conditions: Dict[str, Any],
        category_id: Optional[int] = None,
        priority: Optional[int] = None,
        title: Optional[str] = None,
        content: Optional[str] = None,
        urgency: Optional[int] = None,
        custom_fields: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Check if ticket data matches rule conditions.

        Condition format examples:
        {
            "category_id": 5,           # exact match
            "category_id": [5, 6, 7],   # any of these
            "priority": {"gte": 4},     # priority >= 4
            "keywords": ["urgente", "critico"],  # any keyword in title/content
            "title_regex": "^URGENTE:",  # regex match on title
        }
        """
        if not conditions:
            return True

        # Category match
        if "category_id" in conditions:
            cat_cond = conditions["category_id"]
            if isinstance(cat_cond, list):
                if category_id not in cat_cond:
                    return False
            elif category_id != cat_cond:
                return False

        # Priority match
        if "priority" in conditions:
            pri_cond = conditions["priority"]
            if isinstance(pri_cond, dict):
                if "gte" in pri_cond and (priority is None or priority < pri_cond["gte"]):
                    return False
                if "lte" in pri_cond and (priority is None or priority > pri_cond["lte"]):
                    return False
                if "eq" in pri_cond and priority != pri_cond["eq"]:
                    return False
            elif isinstance(pri_cond, list):
                if priority not in pri_cond:
                    return False
            elif priority != pri_cond:
                return False

        # Urgency match
        if "urgency" in conditions:
            urg_cond = conditions["urgency"]
            if isinstance(urg_cond, dict):
                if "gte" in urg_cond and (urgency is None or urgency < urg_cond["gte"]):
                    return False
            elif urgency != urg_cond:
                return False

        # Keyword match (in title or content)
        if "keywords" in conditions:
            keywords = conditions["keywords"]
            text = f"{title or ''} {content or ''}".lower()

            found = False
            for keyword in keywords:
                if keyword.lower() in text:
                    found = True
                    break

            if not found:
                return False

        # Title regex match
        if "title_regex" in conditions and title:
            pattern = conditions["title_regex"]
            if not re.search(pattern, title, re.IGNORECASE):
                return False

        # Content regex match
        if "content_regex" in conditions and content:
            pattern = conditions["content_regex"]
            if not re.search(pattern, content, re.IGNORECASE):
                return False

        # Custom field matches
        if "custom" in conditions and custom_fields:
            for field, expected in conditions["custom"].items():
                if custom_fields.get(field) != expected:
                    return False

        return True

    def clear_cache(self) -> None:
        """Clear rules cache."""
        self._rules_cache = None


class RulesManager:
    """
    Manager for CRUD operations on routing rules.
    Used by admin endpoints.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_rule(
        self,
        name: str,
        conditions: Dict[str, Any],
        assign_to_user_id: Optional[int] = None,
        assign_to_group_id: Optional[int] = None,
        priority: int = 100,
        description: Optional[str] = None,
        set_priority: Optional[int] = None,
        notify_channel: Optional[str] = None,
    ) -> RoutingRule:
        """Create a new routing rule."""
        rule = RoutingRule(
            name=name,
            description=description,
            priority=priority,
            conditions=conditions,
            assign_to_user_id=assign_to_user_id,
            assign_to_group_id=assign_to_group_id,
            set_priority=set_priority,
            notify_teams_channel=notify_channel,
        )

        self.db.add(rule)
        await self.db.commit()
        await self.db.refresh(rule)

        logger.info("Routing rule created", rule_name=name)
        return rule

    async def get_rule(self, rule_id: int) -> Optional[RoutingRule]:
        """Get a routing rule by ID."""
        return await self.db.get(RoutingRule, rule_id)

    async def get_all_rules(self) -> List[RoutingRule]:
        """Get all routing rules."""
        stmt = select(RoutingRule).order_by(RoutingRule.priority)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def update_rule(
        self,
        rule_id: int,
        **updates,
    ) -> Optional[RoutingRule]:
        """Update a routing rule."""
        rule = await self.get_rule(rule_id)
        if not rule:
            return None

        for key, value in updates.items():
            if hasattr(rule, key):
                setattr(rule, key, value)

        await self.db.commit()
        await self.db.refresh(rule)

        logger.info("Routing rule updated", rule_id=rule_id)
        return rule

    async def delete_rule(self, rule_id: int) -> bool:
        """Delete a routing rule."""
        rule = await self.get_rule(rule_id)
        if not rule:
            return False

        await self.db.delete(rule)
        await self.db.commit()

        logger.info("Routing rule deleted", rule_id=rule_id)
        return True

    async def create_category_mapping(
        self,
        category_id: int,
        category_name: str,
        group_id: int,
        group_name: str,
        default_user_id: Optional[int] = None,
    ) -> CategoryGroupMapping:
        """Create a category to group mapping."""
        mapping = CategoryGroupMapping(
            glpi_category_id=category_id,
            glpi_category_name=category_name,
            default_group_id=group_id,
            default_group_name=group_name,
            default_user_id=default_user_id,
        )

        self.db.add(mapping)
        await self.db.commit()
        await self.db.refresh(mapping)

        return mapping
