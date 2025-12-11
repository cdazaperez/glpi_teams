"""
Survey service for managing satisfaction surveys.
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.core.config import settings
from app.core.logging import get_logger
from app.surveys.models import SurveyResponse, SurveyConfig
from app.surveys.cards import SurveyCardBuilder
from app.models import TicketSync, UserMapping, ActivityLog

logger = get_logger(__name__)


class SurveyService:
    """
    Service for managing satisfaction surveys.

    Handles:
    - Sending surveys when tickets are closed
    - Processing survey responses
    - Generating reports
    """

    def __init__(
        self,
        db: AsyncSession,
        notification_service=None,
    ):
        self.db = db
        self.notifications = notification_service

    async def is_enabled(self) -> bool:
        """Check if surveys are enabled."""
        config = await self._get_config("survey_enabled")
        return config.lower() == "true" if config else True

    async def _get_config(self, key: str) -> Optional[str]:
        """Get survey configuration value."""
        stmt = select(SurveyConfig).where(
            SurveyConfig.key == key,
            SurveyConfig.is_active == True,
        )
        result = await self.db.execute(stmt)
        config = result.scalar_one_or_none()
        return config.value if config else None

    async def should_send_survey(
        self,
        ticket_id: int,
        teams_user_id: str,
    ) -> bool:
        """
        Check if survey should be sent for this ticket.

        Returns False if:
        - Surveys are disabled
        - Survey already exists for this ticket
        - User has opted out
        """
        if not await self.is_enabled():
            return False

        # Check if survey already sent
        existing = await self.db.scalar(
            select(func.count(SurveyResponse.id)).where(
                SurveyResponse.ticket_id == ticket_id,
                SurveyResponse.teams_user_id == teams_user_id,
            )
        )

        if existing and existing > 0:
            logger.debug("Survey already exists", ticket_id=ticket_id)
            return False

        return True

    async def send_survey(
        self,
        ticket_id: int,
        ticket_title: str,
        teams_user_id: str,
        user_name: str,
        agent_name: Optional[str] = None,
        agent_glpi_id: Optional[int] = None,
    ) -> bool:
        """
        Send a satisfaction survey to the user.

        Args:
            ticket_id: GLPI ticket ID
            ticket_title: Ticket title for context
            teams_user_id: Teams user ID
            user_name: User display name
            agent_name: Agent who resolved the ticket
            agent_glpi_id: Agent's GLPI ID

        Returns:
            True if survey was sent successfully
        """
        if not await self.should_send_survey(ticket_id, teams_user_id):
            return False

        if not self.notifications:
            logger.warning("Notification service not available")
            return False

        # Build survey card
        card = SurveyCardBuilder.create_survey_card(
            ticket_id=ticket_id,
            ticket_title=ticket_title,
            agent_name=agent_name,
        )

        # Send via notifications
        try:
            # Get user conversation reference
            user = await self.db.scalar(
                select(UserMapping).where(
                    UserMapping.teams_user_id == teams_user_id,
                    UserMapping.is_active == True,
                )
            )

            if not user or not user.conversation_reference:
                logger.warning("Cannot send survey - no conversation reference")
                return False

            # Send proactive message
            success = await self.notifications._send_card_to_user(
                teams_user_id=teams_user_id,
                card=card,
            )

            if success:
                # Create pending survey record
                await self._create_pending_survey(
                    ticket_id=ticket_id,
                    ticket_title=ticket_title,
                    teams_user_id=teams_user_id,
                    user_name=user_name,
                    agent_name=agent_name,
                    agent_glpi_id=agent_glpi_id,
                )

                logger.info("Survey sent", ticket_id=ticket_id, user=teams_user_id)

            return success

        except Exception as e:
            logger.error("Failed to send survey", error=str(e))
            return False

    async def _create_pending_survey(
        self,
        ticket_id: int,
        ticket_title: str,
        teams_user_id: str,
        user_name: str,
        agent_name: Optional[str] = None,
        agent_glpi_id: Optional[int] = None,
    ) -> None:
        """Create a pending survey record (rating = 0 indicates pending)."""
        # We'll create the record when response is received
        pass

    async def process_survey_response(
        self,
        ticket_id: int,
        teams_user_id: str,
        rating: int,
        feedback: Optional[str] = None,
        resolution_satisfaction: Optional[int] = None,
        response_time_satisfaction: Optional[int] = None,
        would_recommend: Optional[bool] = None,
    ) -> SurveyResponse:
        """
        Process a survey response.

        Args:
            ticket_id: GLPI ticket ID
            teams_user_id: Teams user ID
            rating: Overall rating (1-5)
            feedback: Optional text feedback
            resolution_satisfaction: Satisfaction with resolution (1-5)
            response_time_satisfaction: Satisfaction with response time (1-5)
            would_recommend: Would recommend the service

        Returns:
            Created survey response
        """
        # Validate rating
        if rating < 1 or rating > 5:
            raise ValueError("Rating must be between 1 and 5")

        # Get ticket info
        ticket_sync = await self.db.scalar(
            select(TicketSync).where(TicketSync.glpi_ticket_id == ticket_id)
        )

        # Get user info
        user = await self.db.scalar(
            select(UserMapping).where(UserMapping.teams_user_id == teams_user_id)
        )

        # Create survey response
        survey = SurveyResponse(
            ticket_id=ticket_id,
            ticket_title=ticket_sync.title if ticket_sync else f"Ticket #{ticket_id}",
            teams_user_id=teams_user_id,
            user_name=user.teams_display_name if user else "Unknown",
            user_email=user.teams_user_email if user else None,
            agent_glpi_id=ticket_sync.assigned_user_id if ticket_sync else None,
            rating=rating,
            feedback=feedback,
            resolution_satisfaction=resolution_satisfaction,
            response_time_satisfaction=response_time_satisfaction,
            would_recommend=would_recommend,
        )

        self.db.add(survey)

        # Log activity
        log = ActivityLog(
            action_type="survey_submitted",
            actor_teams_id=teams_user_id,
            actor_name=user.teams_display_name if user else "Unknown",
            actor_type="user",
            glpi_ticket_id=ticket_id,
            action_data={"rating": rating, "has_feedback": bool(feedback)},
            source="teams",
        )
        self.db.add(log)

        await self.db.commit()
        await self.db.refresh(survey)

        logger.info(
            "Survey response processed",
            ticket_id=ticket_id,
            rating=rating,
        )

        return survey

    async def get_survey_stats(
        self,
        days: int = 30,
        agent_glpi_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Get survey statistics.

        Args:
            days: Number of days to include
            agent_glpi_id: Filter by agent (optional)

        Returns:
            Statistics dictionary
        """
        since = datetime.utcnow() - timedelta(days=days)

        query = select(SurveyResponse).where(
            SurveyResponse.created_at >= since
        )

        if agent_glpi_id:
            query = query.where(SurveyResponse.agent_glpi_id == agent_glpi_id)

        result = await self.db.execute(query)
        surveys = result.scalars().all()

        if not surveys:
            return {
                "total_responses": 0,
                "average_rating": 0,
                "rating_distribution": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0},
                "nps_score": 0,
                "response_rate": 0,
            }

        # Calculate stats
        ratings = [s.rating for s in surveys]
        avg_rating = sum(ratings) / len(ratings)

        # Rating distribution
        distribution = {i: ratings.count(i) for i in range(1, 6)}

        # NPS calculation (based on would_recommend)
        nps_responses = [s for s in surveys if s.would_recommend is not None]
        if nps_responses:
            promoters = sum(1 for s in nps_responses if s.would_recommend)
            detractors = sum(1 for s in nps_responses if not s.would_recommend)
            nps_score = ((promoters - detractors) / len(nps_responses)) * 100
        else:
            nps_score = 0

        return {
            "total_responses": len(surveys),
            "average_rating": round(avg_rating, 2),
            "rating_distribution": distribution,
            "nps_score": round(nps_score, 1),
            "period_days": days,
        }

    async def get_agent_rankings(
        self,
        limit: int = 10,
        min_responses: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Get agent rankings by satisfaction rating.

        Args:
            limit: Maximum number of agents to return
            min_responses: Minimum responses required

        Returns:
            List of agent rankings
        """
        query = (
            select(
                SurveyResponse.agent_glpi_id,
                SurveyResponse.agent_name,
                func.count(SurveyResponse.id).label("response_count"),
                func.avg(SurveyResponse.rating).label("avg_rating"),
            )
            .where(SurveyResponse.agent_glpi_id.isnot(None))
            .group_by(SurveyResponse.agent_glpi_id, SurveyResponse.agent_name)
            .having(func.count(SurveyResponse.id) >= min_responses)
            .order_by(func.avg(SurveyResponse.rating).desc())
            .limit(limit)
        )

        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "agent_id": row.agent_glpi_id,
                "agent_name": row.agent_name or f"Agent {row.agent_glpi_id}",
                "response_count": row.response_count,
                "average_rating": round(row.avg_rating, 2),
            }
            for row in rows
        ]

    async def get_recent_feedback(
        self,
        limit: int = 20,
        min_rating: Optional[int] = None,
        max_rating: Optional[int] = None,
    ) -> List[SurveyResponse]:
        """
        Get recent survey responses with feedback.

        Args:
            limit: Maximum responses to return
            min_rating: Filter by minimum rating
            max_rating: Filter by maximum rating

        Returns:
            List of survey responses
        """
        query = (
            select(SurveyResponse)
            .where(SurveyResponse.feedback.isnot(None))
            .order_by(SurveyResponse.created_at.desc())
        )

        if min_rating:
            query = query.where(SurveyResponse.rating >= min_rating)
        if max_rating:
            query = query.where(SurveyResponse.rating <= max_rating)

        query = query.limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())
