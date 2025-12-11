"""
API module.
"""

from app.api import dependencies
from app.api.routes import bot, tickets, webhooks, admin, health

__all__ = ["dependencies", "bot", "tickets", "webhooks", "admin", "health"]
