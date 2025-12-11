"""
Health check endpoints.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.api.dependencies import get_db
from app.schemas import HealthCheckResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthCheckResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    Health check endpoint.

    Used by:
    - Load balancers
    - Kubernetes probes
    - Monitoring systems
    """
    # Check database
    db_connected = False
    try:
        await db.execute("SELECT 1")
        db_connected = True
    except Exception:
        pass

    # Check Redis (if needed)
    redis_connected = False
    try:
        import redis.asyncio as redis
        r = redis.from_url(settings.redis_url)
        await r.ping()
        redis_connected = True
        await r.close()
    except Exception:
        pass

    return HealthCheckResponse(
        status="healthy" if db_connected else "degraded",
        version="1.0.0",
        glpi_connected=True,  # Would need actual check
        database_connected=db_connected,
        redis_connected=redis_connected,
        bot_registered=bool(settings.microsoft_app_id),
    )


@router.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "docs": "/docs",
    }
