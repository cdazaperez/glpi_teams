"""
Ticket management REST API endpoints.

These endpoints can be used for:
- Direct API access
- n8n integration
- Admin operations
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.api.dependencies import get_db, get_glpi_client, get_ticket_service
from app.schemas import (
    TicketCreateRequest,
    TicketResponse,
    TicketListItem,
    TicketListResponse,
    TicketCreatedResponse,
    TicketStatusChangeRequest,
    FollowupCreateRequest,
    FollowupResponse,
    APIResponse,
    PaginationParams,
)
from app.services import TicketService

logger = get_logger(__name__)

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


@router.post("", response_model=APIResponse[TicketCreatedResponse])
async def create_ticket(
    request: TicketCreateRequest,
    teams_user_id: Optional[str] = Query(None, description="Teams user ID"),
    service: TicketService = Depends(get_ticket_service),
):
    """
    Create a new ticket.

    Can be called from:
    - Teams bot (with teams_user_id)
    - n8n workflows
    - Direct API access
    """
    try:
        if not teams_user_id:
            raise HTTPException(
                status_code=400,
                detail="teams_user_id is required"
            )

        result = await service.create_ticket_from_teams(
            request=request,
            teams_user_id=teams_user_id,
        )

        return APIResponse(
            success=True,
            message="Ticket created successfully",
            data=result,
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Failed to create ticket", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to create ticket")


@router.get("/{ticket_id}", response_model=APIResponse[TicketResponse])
async def get_ticket(
    ticket_id: int,
    teams_user_id: Optional[str] = Query(None),
    service: TicketService = Depends(get_ticket_service),
):
    """Get ticket details by ID."""
    try:
        ticket = await service.get_ticket(
            ticket_id=ticket_id,
            teams_user_id=teams_user_id,
        )

        return APIResponse(
            success=True,
            data=ticket,
        )

    except Exception as e:
        logger.error("Failed to get ticket", ticket_id=ticket_id, error=str(e))
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")


@router.get("", response_model=APIResponse[List[TicketListItem]])
async def list_tickets(
    teams_user_id: str = Query(..., description="Teams user ID"),
    status: Optional[List[int]] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    service: TicketService = Depends(get_ticket_service),
):
    """List tickets for a user."""
    try:
        tickets = await service.get_user_tickets(
            teams_user_id=teams_user_id,
            status=status,
            page=page,
            page_size=page_size,
        )

        return APIResponse(
            success=True,
            data=tickets,
        )

    except Exception as e:
        logger.error("Failed to list tickets", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to list tickets")


@router.get("/agent/assigned", response_model=APIResponse[List[TicketListItem]])
async def list_agent_tickets(
    teams_user_id: str = Query(..., description="Agent's Teams user ID"),
    status: Optional[List[int]] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    service: TicketService = Depends(get_ticket_service),
):
    """List tickets assigned to an agent."""
    try:
        tickets = await service.get_agent_tickets(
            teams_user_id=teams_user_id,
            status=status,
            page=page,
            page_size=page_size,
        )

        return APIResponse(
            success=True,
            data=tickets,
        )

    except Exception as e:
        logger.error("Failed to list agent tickets", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to list tickets")


@router.patch("/{ticket_id}/status", response_model=APIResponse[TicketResponse])
async def update_ticket_status(
    ticket_id: int,
    request: TicketStatusChangeRequest,
    teams_user_id: str = Query(...),
    service: TicketService = Depends(get_ticket_service),
):
    """Update ticket status."""
    try:
        ticket = await service.update_ticket_status(
            ticket_id=ticket_id,
            new_status=request.new_status,
            teams_user_id=teams_user_id,
            comment=request.comment,
            solution=request.solution,
        )

        return APIResponse(
            success=True,
            message=f"Ticket status updated to {ticket.status_name}",
            data=ticket,
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Failed to update status", ticket_id=ticket_id, error=str(e))
        raise HTTPException(status_code=500, detail="Failed to update ticket status")


@router.post("/{ticket_id}/comments", response_model=APIResponse[dict])
async def add_comment(
    ticket_id: int,
    request: FollowupCreateRequest,
    teams_user_id: str = Query(...),
    service: TicketService = Depends(get_ticket_service),
):
    """Add a comment/followup to a ticket."""
    try:
        # Override ticket_id from path
        request.ticket_id = ticket_id

        result = await service.add_comment(
            request=request,
            teams_user_id=teams_user_id,
        )

        return APIResponse(
            success=True,
            message="Comment added successfully",
            data=result,
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Failed to add comment", ticket_id=ticket_id, error=str(e))
        raise HTTPException(status_code=500, detail="Failed to add comment")


@router.get("/{ticket_id}/history", response_model=APIResponse[List[dict]])
async def get_ticket_history(
    ticket_id: int,
    limit: int = Query(20, ge=1, le=100),
    service: TicketService = Depends(get_ticket_service),
):
    """Get ticket followup history."""
    try:
        history = await service.get_ticket_history(
            ticket_id=ticket_id,
            limit=limit,
        )

        return APIResponse(
            success=True,
            data=history,
        )

    except Exception as e:
        logger.error("Failed to get history", ticket_id=ticket_id, error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get ticket history")
