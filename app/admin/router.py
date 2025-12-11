"""
Admin Panel Web Routes.

Provides a web-based administration interface for managing
the GLPI-Teams integration.
"""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Request, Depends, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.core.config import settings
from app.core.logging import get_logger
from app.api.dependencies import get_db, get_glpi_client
from app.models import UserMapping, RoutingRule, TicketSync, ActivityLog, SurveyResponse
from app.services import RulesManager, UserService

logger = get_logger(__name__)

router = APIRouter(prefix="/admin", tags=["admin-panel"])

# Templates
templates = Jinja2Templates(directory="app/admin/templates")


# ============================================
# Authentication Middleware (Simple)
# ============================================

async def verify_admin_session(request: Request) -> bool:
    """Simple session verification for admin panel."""
    # In production, implement proper authentication
    admin_token = request.cookies.get("admin_session")
    if settings.debug:
        return True
    if not admin_token or admin_token != settings.secret_key[:32]:
        return False
    return True


async def require_admin(request: Request):
    """Dependency to require admin authentication."""
    if not await verify_admin_session(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return True


# ============================================
# Dashboard
# ============================================

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Main admin dashboard with statistics."""
    # Get statistics
    today = datetime.utcnow().date()
    week_ago = today - timedelta(days=7)

    # Total users
    total_users = await db.scalar(
        select(func.count(UserMapping.id)).where(UserMapping.is_active == True)
    )

    # Total agents
    total_agents = await db.scalar(
        select(func.count(UserMapping.id)).where(
            and_(UserMapping.is_active == True, UserMapping.is_agent == True)
        )
    )

    # Synced tickets
    total_tickets = await db.scalar(select(func.count(TicketSync.id)))

    # Open tickets
    open_tickets = await db.scalar(
        select(func.count(TicketSync.id)).where(TicketSync.status.in_([1, 2, 3, 4]))
    )

    # Tickets created today
    tickets_today = await db.scalar(
        select(func.count(TicketSync.id)).where(
            func.date(TicketSync.created_at) == today
        )
    )

    # Active rules
    active_rules = await db.scalar(
        select(func.count(RoutingRule.id)).where(RoutingRule.is_active == True)
    )

    # Recent activities
    recent_activities_query = (
        select(ActivityLog)
        .order_by(ActivityLog.created_at.desc())
        .limit(10)
    )
    result = await db.execute(recent_activities_query)
    recent_activities = result.scalars().all()

    # Tickets by status (for chart)
    status_stats_query = (
        select(TicketSync.status_name, func.count(TicketSync.id))
        .group_by(TicketSync.status_name)
    )
    result = await db.execute(status_stats_query)
    status_stats = {row[0]: row[1] for row in result.all()}

    # Survey stats
    try:
        avg_rating = await db.scalar(
            select(func.avg(SurveyResponse.rating))
        ) or 0
        total_surveys = await db.scalar(
            select(func.count(SurveyResponse.id))
        ) or 0
    except Exception:
        avg_rating = 0
        total_surveys = 0

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "page_title": "Dashboard",
            "stats": {
                "total_users": total_users or 0,
                "total_agents": total_agents or 0,
                "total_tickets": total_tickets or 0,
                "open_tickets": open_tickets or 0,
                "tickets_today": tickets_today or 0,
                "active_rules": active_rules or 0,
                "avg_rating": round(avg_rating, 1) if avg_rating else 0,
                "total_surveys": total_surveys,
            },
            "status_stats": status_stats,
            "recent_activities": recent_activities,
            "settings": settings,
        }
    )


# ============================================
# User Management
# ============================================

@router.get("/users", response_class=HTMLResponse)
async def admin_users(
    request: Request,
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    search: Optional[str] = None,
    filter_type: Optional[str] = None,
):
    """User mappings management page."""
    page_size = 20
    offset = (page - 1) * page_size

    # Build query
    query = select(UserMapping)

    if search:
        query = query.where(
            UserMapping.teams_user_email.ilike(f"%{search}%") |
            UserMapping.teams_display_name.ilike(f"%{search}%") |
            UserMapping.glpi_username.ilike(f"%{search}%")
        )

    if filter_type == "agents":
        query = query.where(UserMapping.is_agent == True)
    elif filter_type == "users":
        query = query.where(UserMapping.is_agent == False)
    elif filter_type == "inactive":
        query = query.where(UserMapping.is_active == False)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Get paginated results
    query = query.order_by(UserMapping.created_at.desc()).offset(offset).limit(page_size)
    result = await db.execute(query)
    users = result.scalars().all()

    total_pages = (total + page_size - 1) // page_size if total else 1

    return templates.TemplateResponse(
        "users.html",
        {
            "request": request,
            "page_title": "User Management",
            "users": users,
            "page": page,
            "total_pages": total_pages,
            "total": total,
            "search": search,
            "filter_type": filter_type,
        }
    )


@router.post("/users/{user_id}/toggle-agent")
async def toggle_agent_status(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Toggle user agent status."""
    user = await db.get(UserMapping, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_agent = not user.is_agent
    await db.commit()

    return RedirectResponse(url="/admin/users", status_code=303)


@router.post("/users/{user_id}/toggle-active")
async def toggle_active_status(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Toggle user active status."""
    user = await db.get(UserMapping, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = not user.is_active
    await db.commit()

    return RedirectResponse(url="/admin/users", status_code=303)


@router.post("/users/{user_id}/delete")
async def delete_user_mapping(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete user mapping."""
    user = await db.get(UserMapping, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    await db.delete(user)
    await db.commit()

    return RedirectResponse(url="/admin/users", status_code=303)


# ============================================
# Routing Rules Management
# ============================================

@router.get("/rules", response_class=HTMLResponse)
async def admin_rules(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Routing rules management page."""
    query = select(RoutingRule).order_by(RoutingRule.priority)
    result = await db.execute(query)
    rules = result.scalars().all()

    return templates.TemplateResponse(
        "rules.html",
        {
            "request": request,
            "page_title": "Routing Rules",
            "rules": rules,
        }
    )


@router.get("/rules/new", response_class=HTMLResponse)
async def new_rule_form(
    request: Request,
    db: AsyncSession = Depends(get_db),
    glpi=Depends(get_glpi_client),
):
    """New rule creation form."""
    # Get GLPI groups for assignment
    groups = await glpi.get_groups(tech_only=True)
    categories = await glpi.get_categories()

    return templates.TemplateResponse(
        "rule_form.html",
        {
            "request": request,
            "page_title": "Create Routing Rule",
            "rule": None,
            "groups": groups,
            "categories": categories,
        }
    )


@router.post("/rules/new")
async def create_rule(
    request: Request,
    name: str = Form(...),
    description: str = Form(""),
    priority: int = Form(100),
    conditions_json: str = Form("{}"),
    assign_to_group_id: Optional[int] = Form(None),
    assign_to_user_id: Optional[int] = Form(None),
    set_priority: Optional[int] = Form(None),
    is_active: bool = Form(True),
    db: AsyncSession = Depends(get_db),
):
    """Create new routing rule."""
    import json

    try:
        conditions = json.loads(conditions_json) if conditions_json else {}
    except json.JSONDecodeError:
        conditions = {}

    rule = RoutingRule(
        name=name,
        description=description,
        priority=priority,
        conditions=conditions,
        assign_to_group_id=assign_to_group_id,
        assign_to_user_id=assign_to_user_id,
        set_priority=set_priority,
        is_active=is_active,
    )

    db.add(rule)
    await db.commit()

    return RedirectResponse(url="/admin/rules", status_code=303)


@router.get("/rules/{rule_id}/edit", response_class=HTMLResponse)
async def edit_rule_form(
    request: Request,
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    glpi=Depends(get_glpi_client),
):
    """Edit rule form."""
    rule = await db.get(RoutingRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    groups = await glpi.get_groups(tech_only=True)
    categories = await glpi.get_categories()

    return templates.TemplateResponse(
        "rule_form.html",
        {
            "request": request,
            "page_title": f"Edit Rule: {rule.name}",
            "rule": rule,
            "groups": groups,
            "categories": categories,
        }
    )


@router.post("/rules/{rule_id}/edit")
async def update_rule(
    rule_id: int,
    name: str = Form(...),
    description: str = Form(""),
    priority: int = Form(100),
    conditions_json: str = Form("{}"),
    assign_to_group_id: Optional[int] = Form(None),
    assign_to_user_id: Optional[int] = Form(None),
    set_priority: Optional[int] = Form(None),
    is_active: bool = Form(False),
    db: AsyncSession = Depends(get_db),
):
    """Update routing rule."""
    import json

    rule = await db.get(RoutingRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    try:
        conditions = json.loads(conditions_json) if conditions_json else {}
    except json.JSONDecodeError:
        conditions = rule.conditions

    rule.name = name
    rule.description = description
    rule.priority = priority
    rule.conditions = conditions
    rule.assign_to_group_id = assign_to_group_id
    rule.assign_to_user_id = assign_to_user_id
    rule.set_priority = set_priority
    rule.is_active = is_active

    await db.commit()

    return RedirectResponse(url="/admin/rules", status_code=303)


@router.post("/rules/{rule_id}/delete")
async def delete_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete routing rule."""
    rule = await db.get(RoutingRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    await db.delete(rule)
    await db.commit()

    return RedirectResponse(url="/admin/rules", status_code=303)


@router.post("/rules/{rule_id}/toggle")
async def toggle_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Toggle rule active status."""
    rule = await db.get(RoutingRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    rule.is_active = not rule.is_active
    await db.commit()

    return RedirectResponse(url="/admin/rules", status_code=303)


# ============================================
# Activity Logs
# ============================================

@router.get("/logs", response_class=HTMLResponse)
async def admin_logs(
    request: Request,
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    action_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    """Activity logs page."""
    page_size = 50
    offset = (page - 1) * page_size

    query = select(ActivityLog)

    if action_type:
        query = query.where(ActivityLog.action_type == action_type)

    if date_from:
        query = query.where(ActivityLog.created_at >= date_from)

    if date_to:
        query = query.where(ActivityLog.created_at <= date_to)

    # Get total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Get paginated results
    query = query.order_by(ActivityLog.created_at.desc()).offset(offset).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()

    total_pages = (total + page_size - 1) // page_size if total else 1

    # Get distinct action types for filter
    action_types_query = select(ActivityLog.action_type).distinct()
    result = await db.execute(action_types_query)
    action_types = [row[0] for row in result.all()]

    return templates.TemplateResponse(
        "logs.html",
        {
            "request": request,
            "page_title": "Activity Logs",
            "logs": logs,
            "page": page,
            "total_pages": total_pages,
            "total": total,
            "action_type": action_type,
            "action_types": action_types,
            "date_from": date_from,
            "date_to": date_to,
        }
    )


# ============================================
# Survey Results
# ============================================

@router.get("/surveys", response_class=HTMLResponse)
async def admin_surveys(
    request: Request,
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
):
    """Survey results page."""
    page_size = 20
    offset = (page - 1) * page_size

    try:
        query = select(SurveyResponse).order_by(SurveyResponse.created_at.desc())

        count_query = select(func.count(SurveyResponse.id))
        total = await db.scalar(count_query) or 0

        query = query.offset(offset).limit(page_size)
        result = await db.execute(query)
        surveys = result.scalars().all()

        # Statistics
        avg_rating = await db.scalar(select(func.avg(SurveyResponse.rating))) or 0

        # Rating distribution
        rating_dist_query = (
            select(SurveyResponse.rating, func.count(SurveyResponse.id))
            .group_by(SurveyResponse.rating)
            .order_by(SurveyResponse.rating)
        )
        result = await db.execute(rating_dist_query)
        rating_distribution = {row[0]: row[1] for row in result.all()}

    except Exception:
        surveys = []
        total = 0
        avg_rating = 0
        rating_distribution = {}

    total_pages = (total + page_size - 1) // page_size if total else 1

    return templates.TemplateResponse(
        "surveys.html",
        {
            "request": request,
            "page_title": "Survey Results",
            "surveys": surveys,
            "page": page,
            "total_pages": total_pages,
            "total": total,
            "avg_rating": round(avg_rating, 2),
            "rating_distribution": rating_distribution,
        }
    )


# ============================================
# Settings
# ============================================

@router.get("/settings", response_class=HTMLResponse)
async def admin_settings(request: Request):
    """Application settings page."""
    return templates.TemplateResponse(
        "settings.html",
        {
            "request": request,
            "page_title": "Settings",
            "settings": {
                "app_name": settings.app_name,
                "app_env": settings.app_env,
                "debug": settings.debug,
                "glpi_url": settings.glpi_url,
                "enable_attachments": settings.enable_attachments,
                "enable_proactive_notifications": settings.enable_proactive_notifications,
                "enable_glpi_polling": settings.enable_glpi_polling,
                "glpi_poll_interval_seconds": settings.glpi_poll_interval_seconds,
                "n8n_enabled": settings.n8n_enabled,
            },
        }
    )


# ============================================
# Login (Simple)
# ============================================

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Login page."""
    return templates.TemplateResponse(
        "login.html",
        {
            "request": request,
            "page_title": "Admin Login",
        }
    )


@router.post("/login")
async def login(
    request: Request,
    password: str = Form(...),
):
    """Process login."""
    # Simple password check - in production use proper auth
    if password == settings.secret_key[:16]:
        response = RedirectResponse(url="/admin", status_code=303)
        response.set_cookie(
            "admin_session",
            settings.secret_key[:32],
            httponly=True,
            max_age=3600 * 8,  # 8 hours
        )
        return response

    return templates.TemplateResponse(
        "login.html",
        {
            "request": request,
            "page_title": "Admin Login",
            "error": "Invalid password",
        }
    )


@router.get("/logout")
async def logout():
    """Logout."""
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie("admin_session")
    return response
