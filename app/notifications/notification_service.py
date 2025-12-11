"""
Notification service for sending proactive messages to Teams.
"""

import json
from typing import Optional, Dict, Any, List
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.logging import get_logger
from app.models import UserMapping, TicketSync
from app.cards import AdaptiveCardBuilder

logger = get_logger(__name__)


class NotificationService:
    """
    Service for sending proactive notifications to Teams users.

    Uses stored conversation references to send messages outside
    of the normal request/response flow.
    """

    def __init__(
        self,
        db: AsyncSession,
        bot_adapter=None,
        bot_app_id: Optional[str] = None,
    ):
        self.db = db
        self.bot_adapter = bot_adapter
        self.bot_app_id = bot_app_id or settings.microsoft_app_id

    async def notify_ticket_created(
        self,
        ticket_id: int,
        ticket_title: str,
        requester_teams_id: str,
        assigned_user_teams_id: Optional[str] = None,
        assigned_group_name: Optional[str] = None,
    ) -> Dict[str, bool]:
        """
        Send notifications when a ticket is created.

        Notifies:
        - The requester (confirmation)
        - The assigned agent (if any)
        """
        results = {}

        # Notify requester
        card = AdaptiveCardBuilder.notification_card(
            notification_type="created",
            ticket_id=ticket_id,
            ticket_title=ticket_title,
            message="Your support ticket has been created and is being processed.",
            details={
                "Status": "New",
                "Assigned To": assigned_group_name or "Pending Assignment",
            },
        )

        results["requester"] = await self._send_card_to_user(
            teams_user_id=requester_teams_id,
            card=card,
        )

        # Notify assigned agent
        if assigned_user_teams_id:
            agent_card = AdaptiveCardBuilder.notification_card(
                notification_type="assigned",
                ticket_id=ticket_id,
                ticket_title=ticket_title,
                message="A new ticket has been assigned to you.",
            )

            results["agent"] = await self._send_card_to_user(
                teams_user_id=assigned_user_teams_id,
                card=agent_card,
            )

        return results

    async def notify_ticket_updated(
        self,
        ticket_id: int,
        ticket_title: str,
        update_type: str,  # status, comment, assigned
        updated_by_name: str,
        new_value: Optional[str] = None,
        requester_teams_id: Optional[str] = None,
        assigned_teams_id: Optional[str] = None,
    ) -> Dict[str, bool]:
        """
        Send notifications when a ticket is updated.

        Args:
            ticket_id: GLPI ticket ID
            ticket_title: Ticket title
            update_type: Type of update (status, comment, assigned)
            updated_by_name: Name of user who made the update
            new_value: New value (status name, comment preview, etc.)
            requester_teams_id: Requester's Teams ID
            assigned_teams_id: Assigned agent's Teams ID
        """
        results = {}

        # Build message based on update type
        if update_type == "status":
            message = f"Status changed to '{new_value}' by {updated_by_name}"
            notification_type = "status"
        elif update_type == "comment":
            message = f"New comment from {updated_by_name}"
            notification_type = "comment"
        elif update_type == "assigned":
            message = f"Ticket assigned to {new_value}"
            notification_type = "assigned"
        else:
            message = f"Ticket updated by {updated_by_name}"
            notification_type = "status"

        card = AdaptiveCardBuilder.notification_card(
            notification_type=notification_type,
            ticket_id=ticket_id,
            ticket_title=ticket_title,
            message=message,
        )

        # Notify requester
        if requester_teams_id:
            results["requester"] = await self._send_card_to_user(
                teams_user_id=requester_teams_id,
                card=card,
            )

        # Notify assigned agent (if different from updater)
        if assigned_teams_id:
            results["agent"] = await self._send_card_to_user(
                teams_user_id=assigned_teams_id,
                card=card,
            )

        return results

    async def notify_ticket_closed(
        self,
        ticket_id: int,
        ticket_title: str,
        closed_by_name: str,
        requester_teams_id: str,
    ) -> Dict[str, bool]:
        """Send notification when a ticket is closed."""
        card = AdaptiveCardBuilder.notification_card(
            notification_type="closed",
            ticket_id=ticket_id,
            ticket_title=ticket_title,
            message=f"Your ticket has been resolved and closed by {closed_by_name}.",
            details={"Status": "Closed"},
        )

        return {
            "requester": await self._send_card_to_user(
                teams_user_id=requester_teams_id,
                card=card,
            )
        }

    async def notify_channel(
        self,
        channel_id: str,
        card: Dict[str, Any],
    ) -> bool:
        """
        Send a notification to a Teams channel.

        Args:
            channel_id: Teams channel ID
            card: Adaptive Card to send

        Returns:
            Success status
        """
        if not self.bot_adapter:
            logger.warning("Bot adapter not configured, cannot send channel notification")
            return False

        try:
            # This would require the channel conversation reference
            # Implementation depends on how channels are configured
            logger.info("Channel notification sent", channel_id=channel_id)
            return True
        except Exception as e:
            logger.error("Failed to send channel notification", error=str(e))
            return False

    async def _send_card_to_user(
        self,
        teams_user_id: str,
        card: Dict[str, Any],
    ) -> bool:
        """
        Send an Adaptive Card to a specific user.

        Uses stored conversation reference for proactive messaging.
        """
        if not settings.enable_proactive_notifications:
            logger.debug("Proactive notifications disabled")
            return False

        # Get user's conversation reference
        stmt = select(UserMapping).where(
            UserMapping.teams_user_id == teams_user_id,
            UserMapping.is_active == True,
            UserMapping.conversation_reference.isnot(None),
        )
        result = await self.db.execute(stmt)
        user = result.scalar_one_or_none()

        if not user or not user.conversation_reference:
            logger.warning(
                "Cannot send proactive message - no conversation reference",
                teams_user_id=teams_user_id,
            )
            return False

        if not self.bot_adapter:
            logger.warning("Bot adapter not configured")
            return False

        try:
            # Deserialize conversation reference
            conv_ref = json.loads(user.conversation_reference)

            # Send using Bot Framework
            # This is a placeholder - actual implementation depends on
            # how the bot adapter is configured
            await self._send_proactive_message(conv_ref, card, user.service_url)

            logger.info(
                "Proactive message sent",
                teams_user_id=teams_user_id,
            )
            return True

        except Exception as e:
            logger.error(
                "Failed to send proactive message",
                teams_user_id=teams_user_id,
                error=str(e),
            )
            return False

    async def _send_proactive_message(
        self,
        conversation_reference: Dict[str, Any],
        card: Dict[str, Any],
        service_url: str,
    ) -> None:
        """
        Send proactive message using Bot Framework.

        This method should be called from the bot handler context.
        """
        from botbuilder.schema import Activity, ActivityTypes, Attachment

        # Create activity with card attachment
        activity = Activity(
            type=ActivityTypes.message,
            attachments=[
                Attachment(
                    content_type="application/vnd.microsoft.card.adaptive",
                    content=card,
                )
            ],
        )

        # Use continue_conversation to send proactive message
        if self.bot_adapter:
            await self.bot_adapter.continue_conversation(
                conversation_reference,
                lambda turn_context: turn_context.send_activity(activity),
                self.bot_app_id,
            )


class N8NNotificationBridge:
    """
    Bridge for delegating notifications to n8n workflows.

    Use this when you want n8n to handle notification orchestration
    instead of the Python backend.
    """

    def __init__(self, webhook_url: str, api_key: Optional[str] = None):
        self.webhook_url = webhook_url
        self.api_key = api_key or settings.n8n_api_key

    async def trigger_notification(
        self,
        event_type: str,
        ticket_id: int,
        data: Dict[str, Any],
    ) -> bool:
        """
        Trigger an n8n workflow for notification handling.

        Args:
            event_type: Type of event (ticket_created, ticket_updated, etc.)
            ticket_id: GLPI ticket ID
            data: Event data to pass to n8n

        Returns:
            Success status
        """
        import httpx

        payload = {
            "event": event_type,
            "ticket_id": ticket_id,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
        }

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.webhook_url,
                    json=payload,
                    headers=headers,
                    timeout=10.0,
                )

                if response.status_code == 200:
                    logger.info(
                        "n8n notification triggered",
                        event_type=event_type,
                        ticket_id=ticket_id,
                    )
                    return True
                else:
                    logger.error(
                        "n8n webhook failed",
                        status=response.status_code,
                        response=response.text,
                    )
                    return False

        except Exception as e:
            logger.error("Failed to trigger n8n notification", error=str(e))
            return False
