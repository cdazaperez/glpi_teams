"""
Attachment handling module.
"""

from app.attachments.service import (
    AttachmentService,
    AttachmentError,
    TeamsAttachmentHandler,
    ALLOWED_EXTENSIONS,
    MAX_FILE_SIZE,
)

__all__ = [
    "AttachmentService",
    "AttachmentError",
    "TeamsAttachmentHandler",
    "ALLOWED_EXTENSIONS",
    "MAX_FILE_SIZE",
]
