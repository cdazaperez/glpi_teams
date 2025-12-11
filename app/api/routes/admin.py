"""
Admin API endpoints for managing the integration.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.api.dependencies import get_db, get_glpi_client
from app.schemas import (
    APIResponse,
    CategoryInfo,
    GroupInfo,
    UserMappingCreate,
    UserMappingResponse,
)
from app.services import RulesManager, UserService
from app.models import RoutingRule, UserMapping
from app.glpi import GLPIClient

logger = get_logger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ========================================
# User Mappings
# ========================================

@router.get("/users", response_model=APIResponse[List[UserMappingResponse]])
async def list_user_mappings(
    is_agent: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List all user mappings."""
    from sqlalchemy import select

    stmt = select(UserMapping)
    if is_agent is not None:
        stmt = stmt.where(UserMapping.is_agent == is_agent)

    result = await db.execute(stmt)
    users = result.scalars().all()

    return APIResponse(
        success=True,
        data=[UserMappingResponse.model_validate(u) for u in users],
    )


@router.post("/users", response_model=APIResponse[UserMappingResponse])
async def create_user_mapping(
    data: UserMappingCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new user mapping manually."""
    service = UserService(db)

    try:
        mapping = await service.create_mapping(data)
        return APIResponse(
            success=True,
            message="User mapping created",
            data=UserMappingResponse.model_validate(mapping),
        )
    except Exception as e:
        logger.error("Failed to create user mapping", error=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/users/{mapping_id}")
async def delete_user_mapping(
    mapping_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Deactivate a user mapping."""
    mapping = await db.get(UserMapping, mapping_id)
    if not mapping:
        raise HTTPException(status_code=404, detail="User mapping not found")

    mapping.is_active = False
    await db.commit()

    return APIResponse(
        success=True,
        message="User mapping deactivated",
    )


# ========================================
# Routing Rules
# ========================================

@router.get("/rules", response_model=APIResponse[List[dict]])
async def list_routing_rules(
    db: AsyncSession = Depends(get_db),
):
    """List all routing rules."""
    manager = RulesManager(db)
    rules = await manager.get_all_rules()

    return APIResponse(
        success=True,
        data=[r.to_dict() for r in rules],
    )


@router.post("/rules", response_model=APIResponse[dict])
async def create_routing_rule(
    name: str,
    conditions: dict,
    assign_to_user_id: Optional[int] = None,
    assign_to_group_id: Optional[int] = None,
    priority: int = 100,
    description: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Create a new routing rule."""
    manager = RulesManager(db)

    try:
        rule = await manager.create_rule(
            name=name,
            conditions=conditions,
            assign_to_user_id=assign_to_user_id,
            assign_to_group_id=assign_to_group_id,
            priority=priority,
            description=description,
        )

        return APIResponse(
            success=True,
            message="Routing rule created",
            data=rule.to_dict(),
        )
    except Exception as e:
        logger.error("Failed to create rule", error=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/rules/{rule_id}", response_model=APIResponse[dict])
async def update_routing_rule(
    rule_id: int,
    updates: dict,
    db: AsyncSession = Depends(get_db),
):
    """Update a routing rule."""
    manager = RulesManager(db)

    rule = await manager.update_rule(rule_id, **updates)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    return APIResponse(
        success=True,
        message="Rule updated",
        data=rule.to_dict(),
    )


@router.delete("/rules/{rule_id}")
async def delete_routing_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a routing rule."""
    manager = RulesManager(db)

    success = await manager.delete_rule(rule_id)
    if not success:
        raise HTTPException(status_code=404, detail="Rule not found")

    return APIResponse(
        success=True,
        message="Rule deleted",
    )


# ========================================
# GLPI Catalog
# ========================================

@router.get("/catalog/categories", response_model=APIResponse[List[CategoryInfo]])
async def get_categories(
    glpi: GLPIClient = Depends(get_glpi_client),
):
    """Get GLPI categories."""
    try:
        categories = await glpi.get_categories()
        return APIResponse(success=True, data=categories)
    except Exception as e:
        logger.error("Failed to get categories", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to fetch categories")


@router.get("/catalog/groups", response_model=APIResponse[List[GroupInfo]])
async def get_groups(
    tech_only: bool = Query(False),
    glpi: GLPIClient = Depends(get_glpi_client),
):
    """Get GLPI groups."""
    try:
        groups = await glpi.get_groups(tech_only=tech_only)
        return APIResponse(success=True, data=groups)
    except Exception as e:
        logger.error("Failed to get groups", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to fetch groups")


# ========================================
# System Status
# ========================================

@router.get("/status")
async def get_system_status(
    db: AsyncSession = Depends(get_db),
    glpi: GLPIClient = Depends(get_glpi_client),
):
    """Get system status and statistics."""
    from sqlalchemy import select, func
    from app.models import TicketSync, ActivityLog

    # Count synced tickets
    ticket_count = await db.scalar(select(func.count(TicketSync.id)))

    # Count recent activities
    recent_activities = await db.scalar(
        select(func.count(ActivityLog.id))
    )

    # Test GLPI connection
    glpi_status = "connected"
    try:
        await glpi.get_categories()
    except Exception:
        glpi_status = "error"

    return {
        "status": "healthy",
        "glpi_connection": glpi_status,
        "synced_tickets": ticket_count,
        "total_activities": recent_activities,
    }
