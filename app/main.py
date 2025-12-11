"""
FastAPI application entry point.

This is the main application file that configures and runs
the GLPI-Teams integration backend.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.logging import setup_logging, get_logger
from app.database import create_engine, create_session_maker, init_db, close_db
from app.api.dependencies import (
    set_session_maker,
    set_bot_instance,
    get_glpi_client,
    close_glpi_client,
)
from app.api.routes import bot, tickets, webhooks, admin, health
from app.admin import admin_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.

    Manages startup and shutdown of:
    - Database connections
    - GLPI client
    - Bot instance
    - Background tasks
    """
    # Setup logging
    setup_logging()
    logger.info("Starting application", app_name=settings.app_name)

    # Initialize database
    engine = create_engine()
    session_maker = create_session_maker(engine)
    set_session_maker(session_maker)

    # Create tables (in development)
    if settings.debug:
        await init_db(engine)

    # Initialize GLPI client
    glpi = await get_glpi_client()

    # Initialize bot
    from app.bot import TeamsBot
    from app.services import TicketService, UserService, RoutingService

    async with session_maker() as db:
        routing = RoutingService(db)
        user_service = UserService(db, glpi)
        ticket_service = TicketService(db, glpi, routing, user_service)

        bot_instance = TeamsBot(ticket_service, user_service, glpi)
        set_bot_instance(bot_instance)

    # Start polling service if enabled
    polling_task = None
    if settings.enable_glpi_polling:
        from app.notifications import GLPIPollingService, NotificationService
        # Would start polling here
        pass

    logger.info("Application started successfully")

    yield

    # Shutdown
    logger.info("Shutting down application")

    # Stop polling
    if polling_task:
        polling_task.cancel()

    # Close GLPI client
    await close_glpi_client()

    # Close database
    await close_db(engine)

    logger.info("Application shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    app = FastAPI(
        title="GLPI Teams Integration",
        description="Integration between Microsoft Teams and GLPI helpdesk system",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(health.router)
    app.include_router(bot.router)
    app.include_router(tickets.router)
    app.include_router(webhooks.router)
    app.include_router(admin.router)

    # Admin web panel
    app.include_router(admin_router)

    # Mount static files for admin panel
    try:
        app.mount(
            "/admin/static",
            StaticFiles(directory="app/admin/static"),
            name="admin-static"
        )
    except Exception:
        pass  # Static files directory may not exist

    return app


# Create application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
