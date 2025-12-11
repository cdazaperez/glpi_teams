"""
Polling service for detecting changes in GLPI.

Since GLPI doesn't have native webhooks, this service polls
for changes and triggers notifications.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.logging import get_logger
from app.glpi import GLPIClient
from app.models import TicketSync
from app.notifications.notification_service import NotificationService, N8NNotificationBridge

logger = get_logger(__name__)


class GLPIPollingService:
    """
    Service for polling GLPI for ticket changes.

    Compares current ticket state with cached state to detect:
    - Status changes
    - New followups
    - Assignment changes
    """

    def __init__(
        self,
        db: AsyncSession,
        glpi_client: GLPIClient,
        notification_service: NotificationService,
        n8n_bridge: Optional[N8NNotificationBridge] = None,
    ):
        self.db = db
        self.glpi = glpi_client
        self.notifications = notification_service
        self.n8n = n8n_bridge
        self._running = False
        self._last_poll: Optional[datetime] = None

    async def start_polling(self, interval_seconds: Optional[int] = None) -> None:
        """
        Start the polling loop.

        Args:
            interval_seconds: Polling interval in seconds (default from settings)
        """
        if self._running:
            logger.warning("Polling service already running")
            return

        interval = interval_seconds or settings.glpi_poll_interval_seconds
        self._running = True

        logger.info("Starting GLPI polling service", interval_seconds=interval)

        while self._running:
            try:
                await self._poll_changes()
            except Exception as e:
                logger.error("Polling error", error=str(e))

            await asyncio.sleep(interval)

    def stop_polling(self) -> None:
        """Stop the polling loop."""
        self._running = False
        logger.info("Stopping GLPI polling service")

    async def _poll_changes(self) -> None:
        """Poll GLPI for changes since last poll."""
        # Determine time range
        since = self._last_poll or (datetime.utcnow() - timedelta(minutes=5))
        self._last_poll = datetime.utcnow()

        logger.debug("Polling for changes", since=since.isoformat())

        # Get recently modified tickets from GLPI
        try:
            modified_tickets = await self.glpi.get_recently_modified_tickets(
                since=since,
                limit=100,
            )
        except Exception as e:
            logger.error("Failed to fetch modified tickets", error=str(e))
            return

        if not modified_tickets:
            return

        logger.info(f"Found {len(modified_tickets)} modified tickets")

        # Process each modified ticket
        for ticket_data in modified_tickets:
            await self._process_ticket_change(ticket_data)

    async def _process_ticket_change(self, ticket_data: Dict[str, Any]) -> None:
        """
        Process a single ticket change.

        Compares with cached state and triggers appropriate notifications.
        """
        ticket_id = ticket_data["id"]

        # Get cached state
        stmt = select(TicketSync).where(TicketSync.glpi_ticket_id == ticket_id)
        result = await self.db.execute(stmt)
        sync = result.scalar_one_or_none()

        if not sync:
            # New ticket (not created through Teams) - skip for now
            # Could optionally create sync record and notify
            logger.debug("Unknown ticket modified", ticket_id=ticket_id)
            return

        changes_detected = []

        # Check for status change
        new_status = ticket_data.get("status")
        if new_status and new_status != sync.status:
            changes_detected.append({
                "type": "status",
                "old_value": sync.status_name,
                "new_value": ticket_data.get("status_name", str(new_status)),
            })

        # Check for assignment change
        new_assigned = ticket_data.get("assigned_name")
        if new_assigned:
            # Assignment changed - would need to track previous assignment
            pass

        # Get full ticket details for notification
        if changes_detected:
            try:
                full_ticket = await self.glpi.get_ticket(ticket_id)
            except Exception as e:
                logger.error("Failed to get ticket details", ticket_id=ticket_id, error=str(e))
                return

            # Send notifications
            for change in changes_detected:
                await self._send_change_notification(
                    ticket=full_ticket,
                    sync=sync,
                    change=change,
                )

            # Update sync record
            await self._update_sync_record(sync, ticket_data)

    async def _send_change_notification(
        self,
        ticket: Dict[str, Any],
        sync: TicketSync,
        change: Dict[str, Any],
    ) -> None:
        """Send notification for a specific change."""
        change_type = change["type"]

        # Use n8n if enabled
        if settings.n8n_enabled and self.n8n:
            await self.n8n.trigger_notification(
                event_type=f"ticket_{change_type}_changed",
                ticket_id=ticket["id"],
                data={
                    "ticket": ticket,
                    "change": change,
                    "requester_teams_id": sync.requester_teams_id,
                    "assigned_teams_id": sync.assigned_user_teams_id,
                },
            )
            return

        # Send directly
        if change_type == "status":
            if ticket.get("status") in [5, 6]:  # Solved or Closed
                await self.notifications.notify_ticket_closed(
                    ticket_id=ticket["id"],
                    ticket_title=ticket["name"],
                    closed_by_name="System",  # Would need actual user
                    requester_teams_id=sync.requester_teams_id,
                )
            else:
                await self.notifications.notify_ticket_updated(
                    ticket_id=ticket["id"],
                    ticket_title=ticket["name"],
                    update_type="status",
                    updated_by_name="System",
                    new_value=change["new_value"],
                    requester_teams_id=sync.requester_teams_id,
                    assigned_teams_id=sync.assigned_user_teams_id,
                )

    async def _update_sync_record(
        self,
        sync: TicketSync,
        ticket_data: Dict[str, Any],
    ) -> None:
        """Update the sync record with new ticket state."""
        sync.status = ticket_data.get("status", sync.status)
        sync.status_name = ticket_data.get("status_name", sync.status_name)
        sync.priority = ticket_data.get("priority", sync.priority)
        sync.priority_name = ticket_data.get("priority_name", sync.priority_name)

        if ticket_data.get("date_mod"):
            try:
                sync.glpi_date_mod = datetime.fromisoformat(
                    ticket_data["date_mod"].replace("Z", "+00:00")
                )
            except ValueError:
                pass

        await self.db.commit()

    async def check_new_followups(self, ticket_id: int, sync: TicketSync) -> List[Dict[str, Any]]:
        """
        Check for new followups on a ticket.

        Returns list of new followups since last check.
        """
        followups = await self.glpi.get_ticket_followups(ticket_id, limit=10)

        if not followups:
            return []

        new_followups = []
        for fu in followups:
            if sync.last_followup_id and fu["id"] <= sync.last_followup_id:
                continue
            new_followups.append(fu)

        return new_followups


async def create_polling_task(app) -> asyncio.Task:
    """
    Create and start the polling background task.

    Should be called during application startup.
    """
    if not settings.enable_glpi_polling:
        logger.info("GLPI polling disabled")
        return None

    # This would be initialized with proper dependencies
    # from the application context
    polling_service = app.state.polling_service

    task = asyncio.create_task(polling_service.start_polling())

    logger.info("Polling task created")
    return task
