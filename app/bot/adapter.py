"""
Bot Framework adapter configuration.
"""

from botbuilder.core import (
    BotFrameworkAdapterSettings,
    BotFrameworkAdapter,
    TurnContext,
)
from botbuilder.schema import Activity

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AdapterWithErrorHandler(BotFrameworkAdapter):
    """
    Custom adapter with error handling.
    """

    def __init__(self, bot_settings: BotFrameworkAdapterSettings):
        super().__init__(bot_settings)
        self.on_turn_error = self._handle_turn_error

    async def _handle_turn_error(
        self,
        turn_context: TurnContext,
        error: Exception,
    ) -> None:
        """
        Handle errors that occur during bot processing.
        """
        logger.error(
            "Bot turn error",
            error=str(error),
            conversation_id=turn_context.activity.conversation.id if turn_context.activity.conversation else None,
            user_id=turn_context.activity.from_property.id if turn_context.activity.from_property else None,
        )

        # Send error message to user
        try:
            await turn_context.send_activity(
                "I'm sorry, something went wrong. Please try again."
            )
        except Exception as send_error:
            logger.error("Failed to send error message", error=str(send_error))

        # In development, send more details
        if settings.debug:
            try:
                await turn_context.send_activity(f"Debug: {str(error)}")
            except Exception:
                pass


def create_adapter() -> AdapterWithErrorHandler:
    """
    Create and configure the bot adapter.
    """
    bot_settings = BotFrameworkAdapterSettings(
        app_id=settings.microsoft_app_id,
        app_password=settings.microsoft_app_password,
    )

    adapter = AdapterWithErrorHandler(bot_settings)

    logger.info("Bot adapter created")

    return adapter


# Singleton adapter instance
_adapter: AdapterWithErrorHandler = None


def get_adapter() -> AdapterWithErrorHandler:
    """Get the bot adapter singleton."""
    global _adapter
    if _adapter is None:
        _adapter = create_adapter()
    return _adapter
