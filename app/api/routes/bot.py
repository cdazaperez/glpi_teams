"""
Bot messaging endpoint for Azure Bot Service.
"""

from fastapi import APIRouter, Request, Response, Depends, HTTPException
from botbuilder.schema import Activity

from app.core.logging import get_logger
from app.bot import get_adapter, TeamsBot
from app.api.dependencies import get_bot

logger = get_logger(__name__)

router = APIRouter(prefix="/api", tags=["bot"])


@router.post("/messages")
async def messages(
    request: Request,
    bot: TeamsBot = Depends(get_bot),
) -> Response:
    """
    Main endpoint for receiving messages from Azure Bot Service.

    This endpoint receives all incoming activities from Teams.
    """
    # Get request body and headers
    body = await request.json()
    auth_header = request.headers.get("Authorization", "")

    # Create activity from request body
    activity = Activity().deserialize(body)

    logger.info(
        "Incoming activity",
        activity_type=activity.type,
        from_id=activity.from_property.id if activity.from_property else None,
    )

    # Get adapter
    adapter = get_adapter()

    # Process activity
    try:
        response = await adapter.process_activity(
            activity,
            auth_header,
            bot.on_turn,
        )

        if response:
            return Response(
                content=response.body,
                status_code=response.status,
            )

        return Response(status_code=200)

    except Exception as e:
        logger.error("Failed to process activity", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to process message")
