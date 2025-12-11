"""
Webhook endpoints for external integrations.

Used for:
- n8n workflow integration
- GLPI webhooks (if available via plugin)
- External system notifications
"""

from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Header, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.api.dependencies import get_db, get_notification_service
from app.schemas import WebhookPayload, N8NWebhookPayload, APIResponse
from app.notifications import NotificationService

logger = get_logger(__name__)

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


def verify_webhook_token(
    x_webhook_token: Optional[str] = Header(None),
) -> bool:
    """Verify webhook authentication token."""
    # In production, implement proper token verification
    if settings.debug:
        return True

    expected_token = settings.secret_key[:32]  # Use part of secret key
    if x_webhook_token != expected_token:
        raise HTTPException(status_code=401, detail="Invalid webhook token")

    return True


@router.post("/glpi", response_model=APIResponse)
async def glpi_webhook(
    payload: WebhookPayload,
    background_tasks: BackgroundTasks,
    notification_service: NotificationService = Depends(get_notification_service),
    _: bool = Depends(verify_webhook_token),
):
    """
    Receive webhooks from GLPI.

    Note: GLPI doesn't have native webhooks. This endpoint can be used with:
    - GLPI webhook plugins
    - Custom GLPI scripts
    - n8n polling GLPI and forwarding events
    """
    logger.info(
        "GLPI webhook received",
        event_type=payload.event_type,
        data=payload.data,
    )

    event_type = payload.event_type
    data = payload.data

    try:
        # Process based on event type
        if event_type == "ticket_created":
            background_tasks.add_task(
                notification_service.notify_ticket_created,
                ticket_id=data.get("ticket_id"),
                ticket_title=data.get("title"),
                requester_teams_id=data.get("requester_teams_id"),
                assigned_user_teams_id=data.get("assigned_teams_id"),
            )

        elif event_type == "ticket_updated":
            background_tasks.add_task(
                notification_service.notify_ticket_updated,
                ticket_id=data.get("ticket_id"),
                ticket_title=data.get("title"),
                update_type=data.get("update_type", "status"),
                updated_by_name=data.get("updated_by", "System"),
                new_value=data.get("new_value"),
                requester_teams_id=data.get("requester_teams_id"),
                assigned_teams_id=data.get("assigned_teams_id"),
            )

        elif event_type == "ticket_closed":
            background_tasks.add_task(
                notification_service.notify_ticket_closed,
                ticket_id=data.get("ticket_id"),
                ticket_title=data.get("title"),
                closed_by_name=data.get("closed_by", "System"),
                requester_teams_id=data.get("requester_teams_id"),
            )

        elif event_type == "followup_added":
            background_tasks.add_task(
                notification_service.notify_ticket_updated,
                ticket_id=data.get("ticket_id"),
                ticket_title=data.get("title"),
                update_type="comment",
                updated_by_name=data.get("author"),
                requester_teams_id=data.get("requester_teams_id"),
                assigned_teams_id=data.get("assigned_teams_id"),
            )

        return APIResponse(
            success=True,
            message=f"Webhook processed: {event_type}",
        )

    except Exception as e:
        logger.error("Webhook processing failed", error=str(e))
        raise HTTPException(status_code=500, detail="Webhook processing failed")


@router.post("/n8n", response_model=APIResponse)
async def n8n_webhook(
    payload: N8NWebhookPayload,
    background_tasks: BackgroundTasks,
    notification_service: NotificationService = Depends(get_notification_service),
    _: bool = Depends(verify_webhook_token),
):
    """
    Receive webhooks from n8n workflows.

    Allows n8n to trigger actions in the backend:
    - Send Teams notifications
    - Update local state
    - Trigger synchronization
    """
    logger.info(
        "n8n webhook received",
        action=payload.action,
        ticket_id=payload.ticket_id,
    )

    action = payload.action

    try:
        if action == "send_notification":
            # n8n requests to send a Teams notification
            background_tasks.add_task(
                notification_service.notify_ticket_updated,
                ticket_id=payload.ticket_id,
                ticket_title=payload.data.get("title", ""),
                update_type=payload.data.get("type", "status"),
                updated_by_name=payload.data.get("by", "System"),
                new_value=payload.data.get("value"),
                requester_teams_id=payload.data.get("requester_teams_id"),
                assigned_teams_id=payload.data.get("assigned_teams_id"),
            )

        elif action == "sync_ticket":
            # Request to sync a specific ticket
            # Implementation would update local cache from GLPI
            pass

        elif action == "refresh_categories":
            # Request to refresh category cache
            pass

        return APIResponse(
            success=True,
            message=f"n8n action processed: {action}",
        )

    except Exception as e:
        logger.error("n8n webhook failed", error=str(e))
        raise HTTPException(status_code=500, detail="n8n webhook processing failed")


@router.get("/n8n/health")
async def n8n_health():
    """Health check for n8n integration."""
    return {
        "status": "healthy",
        "n8n_enabled": settings.n8n_enabled,
        "timestamp": datetime.utcnow().isoformat(),
    }
