"""
User service - User mapping and resolution logic.
"""

from typing import Optional, List
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_

from app.core.logging import get_logger
from app.glpi import GLPIClient
from app.models import UserMapping
from app.schemas import UserMappingCreate, UserMappingResponse

logger = get_logger(__name__)


class UserService:
    """
    Service for managing user mappings between Teams and GLPI.
    """

    def __init__(self, db: AsyncSession, glpi_client: Optional[GLPIClient] = None):
        self.db = db
        self.glpi = glpi_client

    async def get_mapping_by_teams_id(
        self,
        teams_user_id: str,
    ) -> Optional[UserMapping]:
        """Get user mapping by Teams user ID."""
        stmt = select(UserMapping).where(
            UserMapping.teams_user_id == teams_user_id,
            UserMapping.is_active == True,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_mapping_by_glpi_id(
        self,
        glpi_user_id: int,
    ) -> Optional[UserMapping]:
        """Get user mapping by GLPI user ID."""
        stmt = select(UserMapping).where(
            UserMapping.glpi_user_id == glpi_user_id,
            UserMapping.is_active == True,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_mapping_by_email(
        self,
        email: str,
    ) -> Optional[UserMapping]:
        """Get user mapping by email (Teams or GLPI)."""
        stmt = select(UserMapping).where(
            or_(
                UserMapping.teams_user_email == email,
                UserMapping.glpi_email == email,
            ),
            UserMapping.is_active == True,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create_mapping(
        self,
        teams_user_id: str,
        email: Optional[str] = None,
        teams_display_name: Optional[str] = None,
        teams_tenant_id: Optional[str] = None,
    ) -> Optional[UserMapping]:
        """
        Get existing mapping or create new one by resolving GLPI user.

        This method attempts to:
        1. Find existing mapping by Teams ID
        2. If not found, search GLPI by email
        3. Create mapping if GLPI user found

        Args:
            teams_user_id: Teams user ID
            email: User's email address
            teams_display_name: Display name from Teams
            teams_tenant_id: Azure tenant ID

        Returns:
            User mapping or None if GLPI user not found
        """
        # Try to find existing mapping
        mapping = await self.get_mapping_by_teams_id(teams_user_id)
        if mapping:
            # Update last activity
            mapping.last_activity = datetime.utcnow()
            await self.db.commit()
            return mapping

        # Try to find by email
        if email:
            mapping = await self.get_mapping_by_email(email)
            if mapping:
                # Update Teams info if different
                if mapping.teams_user_id != teams_user_id:
                    mapping.teams_user_id = teams_user_id
                    if teams_display_name:
                        mapping.teams_display_name = teams_display_name
                    if teams_tenant_id:
                        mapping.teams_tenant_id = teams_tenant_id
                    mapping.last_activity = datetime.utcnow()
                    await self.db.commit()
                return mapping

        # Need to resolve from GLPI
        if not self.glpi or not email:
            logger.warning(
                "Cannot resolve user - no GLPI client or email",
                teams_user_id=teams_user_id,
            )
            return None

        # Search GLPI for user by email
        glpi_user = await self.glpi.get_user_by_email(email)

        if not glpi_user:
            logger.warning(
                "GLPI user not found",
                email=email,
                teams_user_id=teams_user_id,
            )
            return None

        # Check if user is a technician (agent)
        groups = await self.glpi.get_user_groups(glpi_user["id"])
        is_agent = any(g.get("is_assign") for g in groups)

        # Create new mapping
        mapping = UserMapping(
            teams_user_id=teams_user_id,
            teams_tenant_id=teams_tenant_id or "",
            teams_user_email=email,
            teams_display_name=teams_display_name or glpi_user.get("name", ""),
            glpi_user_id=glpi_user["id"],
            glpi_username=glpi_user.get("name", ""),
            glpi_email=glpi_user.get("email"),
            is_agent=is_agent,
            last_activity=datetime.utcnow(),
        )

        self.db.add(mapping)
        await self.db.commit()
        await self.db.refresh(mapping)

        logger.info(
            "User mapping created",
            teams_user_id=teams_user_id,
            glpi_user_id=glpi_user["id"],
            is_agent=is_agent,
        )

        return mapping

    async def create_mapping(
        self,
        data: UserMappingCreate,
    ) -> UserMapping:
        """Create a new user mapping manually."""
        mapping = UserMapping(
            teams_user_id=data.teams_user_id,
            teams_tenant_id=data.teams_tenant_id,
            teams_user_email=data.teams_user_email,
            teams_display_name=data.teams_display_name,
            glpi_user_id=data.glpi_user_id,
            glpi_username=data.glpi_username,
            glpi_email=data.glpi_email,
            is_agent=data.is_agent,
        )

        self.db.add(mapping)
        await self.db.commit()
        await self.db.refresh(mapping)

        return mapping

    async def update_conversation_reference(
        self,
        teams_user_id: str,
        conversation_reference: str,
        service_url: str,
    ) -> Optional[UserMapping]:
        """
        Update conversation reference for proactive messaging.

        Args:
            teams_user_id: Teams user ID
            conversation_reference: Serialized conversation reference
            service_url: Teams service URL

        Returns:
            Updated mapping or None if not found
        """
        mapping = await self.get_mapping_by_teams_id(teams_user_id)

        if mapping:
            mapping.conversation_reference = conversation_reference
            mapping.service_url = service_url
            mapping.last_activity = datetime.utcnow()
            await self.db.commit()
            await self.db.refresh(mapping)

        return mapping

    async def get_agents(self) -> List[UserMapping]:
        """Get all agent (technician) user mappings."""
        stmt = select(UserMapping).where(
            UserMapping.is_agent == True,
            UserMapping.is_active == True,
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_agents_with_conversation_ref(self) -> List[UserMapping]:
        """Get agents who have conversation references (can receive proactive messages)."""
        stmt = select(UserMapping).where(
            UserMapping.is_agent == True,
            UserMapping.is_active == True,
            UserMapping.conversation_reference.isnot(None),
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def deactivate_mapping(self, teams_user_id: str) -> bool:
        """Deactivate a user mapping."""
        mapping = await self.get_mapping_by_teams_id(teams_user_id)

        if mapping:
            mapping.is_active = False
            await self.db.commit()
            return True

        return False
