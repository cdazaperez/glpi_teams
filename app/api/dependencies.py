"""
FastAPI dependency injection functions.
"""

from typing import AsyncGenerator, Optional

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Database session maker - will be set during app startup
_async_session_maker = None


def set_session_maker(session_maker):
    """Set the async session maker (called during app startup)."""
    global _async_session_maker
    _async_session_maker = session_maker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    if _async_session_maker is None:
        raise RuntimeError("Database not initialized")

    async with _async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


# GLPI client singleton
_glpi_client = None


async def get_glpi_client():
    """Get GLPI client instance."""
    global _glpi_client

    if _glpi_client is None:
        from app.glpi import GLPIClient
        _glpi_client = GLPIClient()
        await _glpi_client.__aenter__()

    return _glpi_client


async def close_glpi_client():
    """Close GLPI client (called during shutdown)."""
    global _glpi_client
    if _glpi_client:
        await _glpi_client.__aexit__(None, None, None)
        _glpi_client = None


# Bot instance - will be set during app startup
_bot_instance = None


def set_bot_instance(bot):
    """Set the bot instance."""
    global _bot_instance
    _bot_instance = bot


def get_bot():
    """Get bot instance."""
    if _bot_instance is None:
        raise RuntimeError("Bot not initialized")
    return _bot_instance


# Service factories
async def get_ticket_service(
    db: AsyncSession = Depends(get_db),
    glpi = Depends(get_glpi_client),
):
    """Get ticket service instance."""
    from app.services import TicketService, RoutingService, UserService

    routing = RoutingService(db)
    user_service = UserService(db, glpi)

    return TicketService(
        db=db,
        glpi_client=glpi,
        routing_service=routing,
        user_service=user_service,
    )


async def get_user_service(
    db: AsyncSession = Depends(get_db),
    glpi = Depends(get_glpi_client),
):
    """Get user service instance."""
    from app.services import UserService
    return UserService(db, glpi)


async def get_notification_service(
    db: AsyncSession = Depends(get_db),
):
    """Get notification service instance."""
    from app.notifications import NotificationService
    from app.bot import get_adapter

    adapter = get_adapter()
    return NotificationService(
        db=db,
        bot_adapter=adapter,
    )
