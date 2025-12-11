"""
Microsoft Teams Bot implementation using Bot Framework.

This bot handles all Teams interactions including:
- Message commands
- Adaptive Card submissions
- Proactive notifications
"""

import json
import re
from typing import Optional, Dict, Any, List

from botbuilder.core import (
    ActivityHandler,
    TurnContext,
    CardFactory,
    MessageFactory,
)
from botbuilder.schema import (
    Activity,
    ActivityTypes,
    ChannelAccount,
    ConversationReference,
    Attachment,
)

from app.core.config import settings
from app.core.logging import get_logger
from app.cards import AdaptiveCardBuilder
from app.schemas import TicketCreateRequest, FollowupCreateRequest
from app.surveys.cards import SurveyCardBuilder

logger = get_logger(__name__)


class TeamsBot(ActivityHandler):
    """
    Main bot handler for Teams interactions.

    Handles:
    - Text messages (commands)
    - Adaptive Card submissions
    - Conversation updates
    """

    def __init__(self, ticket_service, user_service, glpi_client, survey_service=None):
        """
        Initialize the bot.

        Args:
            ticket_service: TicketService instance
            user_service: UserService instance
            glpi_client: GLPIClient instance
            survey_service: SurveyService instance (optional)
        """
        super().__init__()
        self.ticket_service = ticket_service
        self.user_service = user_service
        self.glpi = glpi_client
        self.survey_service = survey_service

        # Command patterns
        self.commands = {
            r"^(crear ticket|new ticket|create ticket)$": self._handle_create_ticket,
            r"^(mis tickets|my tickets)$": self._handle_list_tickets,
            r"^ticket\s*#?(\d+)$": self._handle_view_ticket,
            r"^(dashboard|tablero)$": self._handle_dashboard,
            r"^(help|ayuda|\?)$": self._handle_help,
        }

    async def on_message_activity(self, turn_context: TurnContext) -> None:
        """Handle incoming messages."""
        # Store conversation reference for proactive messaging
        await self._store_conversation_reference(turn_context)

        # Check if this is an Adaptive Card submission
        if turn_context.activity.value:
            await self._handle_card_submission(turn_context)
            return

        # Process text command
        text = turn_context.activity.text.strip().lower() if turn_context.activity.text else ""

        # Try to match command
        for pattern, handler in self.commands.items():
            match = re.match(pattern, text, re.IGNORECASE)
            if match:
                await handler(turn_context, match)
                return

        # No command matched - show help
        await self._handle_help(turn_context, None)

    async def on_members_added_activity(
        self,
        members_added: List[ChannelAccount],
        turn_context: TurnContext,
    ) -> None:
        """Handle new members joining the conversation."""
        for member in members_added:
            if member.id != turn_context.activity.recipient.id:
                # Send welcome message
                card = AdaptiveCardBuilder.welcome_card()
                await self._send_card(turn_context, card)

    async def _handle_card_submission(self, turn_context: TurnContext) -> None:
        """Process Adaptive Card form submissions."""
        data = turn_context.activity.value
        action = data.get("action")

        logger.info("Card submission received", action=action, data=data)

        handlers = {
            "createTicket": self._process_ticket_creation,
            "viewTicket": self._process_view_ticket,
            "changeStatus": self._process_status_change,
            "addComment": self._process_add_comment,
            "closeTicket": self._process_close_ticket,
            "showCreateForm": self._show_create_form,
            "listTickets": self._handle_list_tickets,
            "listAgentTickets": self._handle_agent_tickets,
            "showDashboard": self._handle_dashboard,
            "cancel": self._handle_cancel,
            # Survey handlers
            "submitSurvey": self._process_survey_submission,
            "skipSurvey": self._process_skip_survey,
            "quickRating": self._process_quick_rating,
        }

        handler = handlers.get(action)
        if handler:
            await handler(turn_context, data)
        else:
            logger.warning("Unknown card action", action=action)
            await turn_context.send_activity("Unknown action. Please try again.")

    # ========================================
    # Command Handlers
    # ========================================

    async def _handle_create_ticket(
        self,
        turn_context: TurnContext,
        match: Optional[re.Match],
    ) -> None:
        """Show ticket creation form."""
        await self._show_create_form(turn_context, {})

    async def _show_create_form(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Display the ticket creation form."""
        try:
            # Fetch categories from GLPI
            categories = await self.glpi.get_categories()
            cat_list = [{"id": c.id, "name": c.name, "completename": c.completename} for c in categories]

            card = AdaptiveCardBuilder.create_ticket_form(categories=cat_list)
            await self._send_card(turn_context, card)

        except Exception as e:
            logger.error("Failed to show create form", error=str(e))
            await turn_context.send_activity(
                "Sorry, I couldn't load the ticket form. Please try again."
            )

    async def _handle_list_tickets(
        self,
        turn_context: TurnContext,
        match: Optional[re.Match] = None,
    ) -> None:
        """List user's tickets."""
        try:
            teams_user_id = turn_context.activity.from_property.id

            tickets = await self.ticket_service.get_user_tickets(
                teams_user_id=teams_user_id,
                page=1,
                page_size=10,
            )

            ticket_list = [t.model_dump() for t in tickets]
            card = AdaptiveCardBuilder.ticket_list_card(
                tickets=ticket_list,
                title="Your Tickets",
                empty_message="You don't have any open tickets.",
            )

            await self._send_card(turn_context, card)

        except Exception as e:
            logger.error("Failed to list tickets", error=str(e))
            await turn_context.send_activity(
                "Sorry, I couldn't retrieve your tickets. Please try again."
            )

    async def _handle_agent_tickets(
        self,
        turn_context: TurnContext,
        data: Optional[Dict] = None,
    ) -> None:
        """List tickets assigned to agent."""
        try:
            teams_user_id = turn_context.activity.from_property.id

            tickets = await self.ticket_service.get_agent_tickets(
                teams_user_id=teams_user_id,
                page=1,
                page_size=10,
            )

            ticket_list = [t.model_dump() for t in tickets]
            card = AdaptiveCardBuilder.ticket_list_card(
                tickets=ticket_list,
                title="Assigned Tickets",
                empty_message="You don't have any assigned tickets.",
            )

            await self._send_card(turn_context, card)

        except Exception as e:
            logger.error("Failed to list agent tickets", error=str(e))
            await turn_context.send_activity(
                "Sorry, I couldn't retrieve your assigned tickets."
            )

    async def _handle_view_ticket(
        self,
        turn_context: TurnContext,
        match: re.Match,
    ) -> None:
        """View a specific ticket."""
        ticket_id = int(match.group(1))
        await self._process_view_ticket(turn_context, {"ticketId": ticket_id})

    async def _handle_dashboard(
        self,
        turn_context: TurnContext,
        match: Optional[re.Match] = None,
    ) -> None:
        """Show agent dashboard."""
        try:
            teams_user_id = turn_context.activity.from_property.id

            # Get user mapping
            user = await self.user_service.get_mapping_by_teams_id(teams_user_id)

            if not user or not user.is_agent:
                await turn_context.send_activity(
                    "The dashboard is only available for support agents."
                )
                return

            # Get assigned tickets
            tickets = await self.ticket_service.get_agent_tickets(
                teams_user_id=teams_user_id,
                page=1,
                page_size=20,
            )

            ticket_list = [t.model_dump() for t in tickets]
            card = AdaptiveCardBuilder.agent_dashboard_card(
                tickets=ticket_list,
                agent_name=user.teams_display_name,
            )

            await self._send_card(turn_context, card)

        except Exception as e:
            logger.error("Failed to show dashboard", error=str(e))
            await turn_context.send_activity(
                "Sorry, I couldn't load the dashboard."
            )

    async def _handle_help(
        self,
        turn_context: TurnContext,
        match: Optional[re.Match],
    ) -> None:
        """Show help message."""
        card = AdaptiveCardBuilder.welcome_card()
        await self._send_card(turn_context, card)

    async def _handle_cancel(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Handle cancel action."""
        await turn_context.send_activity("Operation cancelled.")

    # ========================================
    # Card Submission Processors
    # ========================================

    async def _process_ticket_creation(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process ticket creation form submission."""
        try:
            teams_user_id = turn_context.activity.from_property.id
            teams_email = turn_context.activity.from_property.aad_object_id

            # Get user email from Teams profile
            user_email = await self._get_user_email(turn_context)

            # Create request
            request = TicketCreateRequest(
                name=data.get("ticketTitle", ""),
                content=data.get("ticketDescription", ""),
                itilcategories_id=int(data["ticketCategory"]) if data.get("ticketCategory") else None,
                urgency=3,  # Default to medium
                type=int(data.get("ticketType", 1)),
                requester_email=user_email,
                requester_teams_id=teams_user_id,
            )

            # Create ticket
            result = await self.ticket_service.create_ticket_from_teams(
                request=request,
                teams_user_id=teams_user_id,
                teams_conversation_id=turn_context.activity.conversation.id,
            )

            # Send confirmation card
            card = AdaptiveCardBuilder.ticket_created_confirmation(
                ticket_id=result.id,
                title=result.name,
                status_name=result.status_name,
                assigned_user=result.assigned_user,
                assigned_group=result.assigned_group,
            )

            await self._send_card(turn_context, card)

            logger.info("Ticket created via Teams", ticket_id=result.id)

        except ValueError as e:
            logger.warning("Ticket creation validation error", error=str(e))
            card = AdaptiveCardBuilder.error_card(
                title="Validation Error",
                message=str(e),
            )
            await self._send_card(turn_context, card)

        except Exception as e:
            logger.error("Failed to create ticket", error=str(e))
            card = AdaptiveCardBuilder.error_card(
                title="Error Creating Ticket",
                message="An error occurred while creating your ticket. Please try again.",
            )
            await self._send_card(turn_context, card)

    async def _process_view_ticket(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process view ticket request."""
        try:
            ticket_id = int(data.get("ticketId", 0))
            teams_user_id = turn_context.activity.from_property.id

            if not ticket_id:
                await turn_context.send_activity("Please specify a ticket ID.")
                return

            # Get ticket
            ticket = await self.ticket_service.get_ticket(
                ticket_id=ticket_id,
                teams_user_id=teams_user_id,
            )

            # Get followups
            followups = await self.ticket_service.get_ticket_history(
                ticket_id=ticket_id,
                limit=5,
            )

            # Check if user is agent
            user = await self.user_service.get_mapping_by_teams_id(teams_user_id)
            is_agent = user.is_agent if user else False

            # Build and send card
            card = AdaptiveCardBuilder.ticket_detail_card(
                ticket=ticket.model_dump(),
                followups=followups,
                is_agent=is_agent,
            )

            await self._send_card(turn_context, card)

        except Exception as e:
            logger.error("Failed to view ticket", error=str(e), ticket_id=data.get("ticketId"))
            card = AdaptiveCardBuilder.error_card(
                title="Ticket Not Found",
                message=f"Could not retrieve ticket #{data.get('ticketId')}.",
            )
            await self._send_card(turn_context, card)

    async def _process_status_change(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process ticket status change."""
        try:
            ticket_id = int(data.get("ticketId", 0))
            new_status = int(data.get("newStatus", 0))
            comment = data.get("statusComment")
            teams_user_id = turn_context.activity.from_property.id

            if not ticket_id or not new_status:
                await turn_context.send_activity("Missing required information.")
                return

            # Update ticket
            ticket = await self.ticket_service.update_ticket_status(
                ticket_id=ticket_id,
                new_status=new_status,
                teams_user_id=teams_user_id,
                comment=comment,
            )

            await turn_context.send_activity(
                f"Ticket #{ticket_id} status updated to {ticket.status_name}."
            )

            # Refresh ticket view
            await self._process_view_ticket(turn_context, {"ticketId": ticket_id})

        except Exception as e:
            logger.error("Failed to change status", error=str(e))
            card = AdaptiveCardBuilder.error_card(
                title="Error",
                message="Failed to update ticket status.",
            )
            await self._send_card(turn_context, card)

    async def _process_add_comment(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process add comment request."""
        try:
            ticket_id = int(data.get("ticketId", 0))
            comment_text = data.get("commentText", "").strip()
            teams_user_id = turn_context.activity.from_property.id

            if not ticket_id or not comment_text:
                await turn_context.send_activity("Please enter a comment.")
                return

            request = FollowupCreateRequest(
                ticket_id=ticket_id,
                content=comment_text,
                is_private=False,
            )

            await self.ticket_service.add_comment(
                request=request,
                teams_user_id=teams_user_id,
            )

            await turn_context.send_activity(
                f"Comment added to ticket #{ticket_id}."
            )

            # Refresh ticket view
            await self._process_view_ticket(turn_context, {"ticketId": ticket_id})

        except Exception as e:
            logger.error("Failed to add comment", error=str(e))
            await turn_context.send_activity("Failed to add comment. Please try again.")

    async def _process_close_ticket(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process ticket closure."""
        try:
            ticket_id = int(data.get("ticketId", 0))
            solution = data.get("solutionText", "").strip()
            teams_user_id = turn_context.activity.from_property.id

            if not ticket_id or not solution:
                await turn_context.send_activity("Please provide a solution to close the ticket.")
                return

            ticket = await self.ticket_service.update_ticket_status(
                ticket_id=ticket_id,
                new_status=5,  # Solved
                teams_user_id=teams_user_id,
                solution=solution,
            )

            await turn_context.send_activity(
                f"Ticket #{ticket_id} has been closed."
            )

            # Refresh ticket view
            await self._process_view_ticket(turn_context, {"ticketId": ticket_id})

        except Exception as e:
            logger.error("Failed to close ticket", error=str(e))
            await turn_context.send_activity("Failed to close ticket. Please try again.")

    # ========================================
    # Helper Methods
    # ========================================

    async def _send_card(
        self,
        turn_context: TurnContext,
        card: Dict[str, Any],
    ) -> None:
        """Send an Adaptive Card."""
        attachment = Attachment(
            content_type="application/vnd.microsoft.card.adaptive",
            content=card,
        )

        message = MessageFactory.attachment(attachment)
        await turn_context.send_activity(message)

    async def _store_conversation_reference(
        self,
        turn_context: TurnContext,
    ) -> None:
        """Store conversation reference for proactive messaging."""
        try:
            conv_ref = TurnContext.get_conversation_reference(turn_context.activity)
            teams_user_id = turn_context.activity.from_property.id

            # Serialize conversation reference
            conv_ref_dict = {
                "activityId": conv_ref.activity_id,
                "bot": {"id": conv_ref.bot.id, "name": conv_ref.bot.name} if conv_ref.bot else None,
                "channelId": conv_ref.channel_id,
                "conversation": {
                    "id": conv_ref.conversation.id,
                    "tenantId": conv_ref.conversation.tenant_id,
                } if conv_ref.conversation else None,
                "serviceUrl": conv_ref.service_url,
                "user": {"id": conv_ref.user.id, "name": conv_ref.user.name} if conv_ref.user else None,
            }

            await self.user_service.update_conversation_reference(
                teams_user_id=teams_user_id,
                conversation_reference=json.dumps(conv_ref_dict),
                service_url=conv_ref.service_url,
            )

        except Exception as e:
            logger.warning("Failed to store conversation reference", error=str(e))

    async def _get_user_email(self, turn_context: TurnContext) -> Optional[str]:
        """Get user email from Teams activity."""
        # Try to get from activity
        if hasattr(turn_context.activity.from_property, "email"):
            return turn_context.activity.from_property.email

        # Try AAD object ID as fallback to query Graph API
        # This would require additional Graph API call
        return None

    # ========================================
    # Survey Handlers
    # ========================================

    async def _process_survey_submission(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process full survey submission."""
        try:
            if not self.survey_service:
                await turn_context.send_activity("Survey service is not available.")
                return

            ticket_id = int(data.get("ticketId", 0))
            teams_user_id = turn_context.activity.from_property.id

            # Extract survey data
            rating = int(data.get("rating", 0))
            feedback = data.get("feedback", "").strip() or None
            resolution_satisfaction = int(data.get("resolutionSatisfaction", 0)) or None
            response_time_satisfaction = int(data.get("responseTimeSatisfaction", 0)) or None
            would_recommend = data.get("wouldRecommend", "").lower() == "true"

            if not rating:
                await turn_context.send_activity("Please select a rating before submitting.")
                return

            # Process the survey
            survey = await self.survey_service.process_survey_response(
                ticket_id=ticket_id,
                teams_user_id=teams_user_id,
                rating=rating,
                feedback=feedback,
                resolution_satisfaction=resolution_satisfaction,
                response_time_satisfaction=response_time_satisfaction,
                would_recommend=would_recommend,
            )

            # Send thank you card
            thank_you_card = SurveyCardBuilder.survey_thank_you_card(rating=rating)
            await self._send_card(turn_context, thank_you_card)

            logger.info(
                "Survey submitted",
                ticket_id=ticket_id,
                rating=rating,
                user=teams_user_id,
            )

        except ValueError as e:
            logger.warning("Survey validation error", error=str(e))
            await turn_context.send_activity(f"Invalid survey data: {str(e)}")

        except Exception as e:
            logger.error("Failed to process survey", error=str(e))
            await turn_context.send_activity(
                "Sorry, we couldn't process your feedback. Please try again later."
            )

    async def _process_skip_survey(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process survey skip action."""
        try:
            ticket_id = data.get("ticketId", "Unknown")
            teams_user_id = turn_context.activity.from_property.id

            logger.info(
                "Survey skipped",
                ticket_id=ticket_id,
                user=teams_user_id,
            )

            await turn_context.send_activity(
                "No problem! Your feedback is always welcome if you change your mind. "
                "Thanks for using our support service."
            )

        except Exception as e:
            logger.error("Failed to process skip survey", error=str(e))

    async def _process_quick_rating(
        self,
        turn_context: TurnContext,
        data: Dict[str, Any],
    ) -> None:
        """Process quick one-click rating."""
        try:
            if not self.survey_service:
                await turn_context.send_activity("Survey service is not available.")
                return

            ticket_id = int(data.get("ticketId", 0))
            rating = int(data.get("rating", 0))
            teams_user_id = turn_context.activity.from_property.id

            if not ticket_id or not rating:
                await turn_context.send_activity("Invalid rating data.")
                return

            # Process the quick rating
            survey = await self.survey_service.process_survey_response(
                ticket_id=ticket_id,
                teams_user_id=teams_user_id,
                rating=rating,
            )

            # Send thank you card
            thank_you_card = SurveyCardBuilder.survey_thank_you_card(rating=rating)
            await self._send_card(turn_context, thank_you_card)

            logger.info(
                "Quick rating submitted",
                ticket_id=ticket_id,
                rating=rating,
                user=teams_user_id,
            )

        except Exception as e:
            logger.error("Failed to process quick rating", error=str(e))
            await turn_context.send_activity(
                "Sorry, we couldn't record your rating. Please try again."
            )
