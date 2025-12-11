"""
Attachment service for handling file uploads.

Supports:
- Uploading files from Teams to GLPI
- Downloading files from GLPI to Teams
- Local temporary storage
"""

import os
import uuid
import base64
import mimetypes
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any, BinaryIO

import httpx
import aiofiles
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.logging import get_logger
from app.glpi import GLPIClient

logger = get_logger(__name__)

# Allowed file types
ALLOWED_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
    '.txt', '.csv', '.log',
    '.png', '.jpg', '.jpeg', '.gif', '.bmp',
    '.zip', '.rar', '.7z',
    '.eml', '.msg',
}

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


class AttachmentError(Exception):
    """Base exception for attachment errors."""
    pass


class AttachmentService:
    """
    Service for managing file attachments.

    Handles:
    - Validation of file types and sizes
    - Temporary storage of files
    - Upload to GLPI
    - Download from GLPI
    """

    def __init__(
        self,
        db: AsyncSession,
        glpi_client: GLPIClient,
        storage_path: Optional[str] = None,
    ):
        self.db = db
        self.glpi = glpi_client
        self.storage_path = Path(storage_path or "/tmp/glpi_teams_attachments")
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def validate_file(
        self,
        filename: str,
        file_size: int,
    ) -> None:
        """
        Validate file before processing.

        Args:
            filename: Name of the file
            file_size: Size in bytes

        Raises:
            AttachmentError: If validation fails
        """
        if not settings.enable_attachments:
            raise AttachmentError("Attachments are disabled")

        # Check extension
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise AttachmentError(
                f"File type '{ext}' not allowed. "
                f"Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )

        # Check size
        if file_size > MAX_FILE_SIZE:
            max_mb = MAX_FILE_SIZE / (1024 * 1024)
            raise AttachmentError(f"File size exceeds maximum of {max_mb} MB")

    async def save_temp_file(
        self,
        content: bytes,
        filename: str,
    ) -> str:
        """
        Save file to temporary storage.

        Args:
            content: File content as bytes
            filename: Original filename

        Returns:
            Path to saved file
        """
        # Generate unique filename
        unique_id = str(uuid.uuid4())[:8]
        safe_filename = f"{unique_id}_{filename}"
        file_path = self.storage_path / safe_filename

        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(content)

        logger.info("Temp file saved", path=str(file_path), size=len(content))
        return str(file_path)

    async def download_from_teams(
        self,
        download_url: str,
        filename: str,
        auth_token: str,
    ) -> str:
        """
        Download file from Teams message attachment.

        Args:
            download_url: Teams file download URL
            filename: Original filename
            auth_token: Bot authentication token

        Returns:
            Path to downloaded file
        """
        async with httpx.AsyncClient() as client:
            headers = {"Authorization": f"Bearer {auth_token}"}
            response = await client.get(download_url, headers=headers)

            if response.status_code != 200:
                raise AttachmentError(f"Failed to download file: {response.status_code}")

            return await self.save_temp_file(response.content, filename)

    async def upload_to_glpi(
        self,
        file_path: str,
        ticket_id: int,
        filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Upload file to GLPI ticket.

        Args:
            file_path: Path to local file
            ticket_id: GLPI ticket ID
            filename: Override filename (optional)

        Returns:
            GLPI document data
        """
        path = Path(file_path)

        if not path.exists():
            raise AttachmentError(f"File not found: {file_path}")

        actual_filename = filename or path.name

        # Read file content
        async with aiofiles.open(path, 'rb') as f:
            content = await f.read()

        # Encode as base64 for GLPI API
        content_b64 = base64.b64encode(content).decode('utf-8')

        # Get mime type
        mime_type, _ = mimetypes.guess_type(actual_filename)
        mime_type = mime_type or 'application/octet-stream'

        # Upload to GLPI
        document_data = await self._create_glpi_document(
            filename=actual_filename,
            content_b64=content_b64,
            mime_type=mime_type,
        )

        # Link document to ticket
        if document_data:
            await self._link_document_to_ticket(
                document_id=document_data['id'],
                ticket_id=ticket_id,
            )

        logger.info(
            "File uploaded to GLPI",
            filename=actual_filename,
            ticket_id=ticket_id,
            document_id=document_data.get('id'),
        )

        # Clean up temp file
        try:
            path.unlink()
        except Exception:
            pass

        return document_data

    async def _create_glpi_document(
        self,
        filename: str,
        content_b64: str,
        mime_type: str,
    ) -> Dict[str, Any]:
        """Create a document in GLPI."""
        # GLPI document creation with inline content
        document_data = {
            "input": {
                "name": filename,
                "filename": filename,
                "mime": mime_type,
                "_filename": [filename],
                "_content": [content_b64],
            }
        }

        result = await self.glpi._request(
            "POST",
            "Document",
            json_data=document_data,
        )

        return result

    async def _link_document_to_ticket(
        self,
        document_id: int,
        ticket_id: int,
    ) -> None:
        """Link a document to a ticket."""
        link_data = {
            "input": {
                "documents_id": document_id,
                "items_id": ticket_id,
                "itemtype": "Ticket",
            }
        }

        await self.glpi._request(
            "POST",
            "Document_Item",
            json_data=link_data,
        )

    async def get_ticket_attachments(
        self,
        ticket_id: int,
    ) -> List[Dict[str, Any]]:
        """
        Get list of attachments for a ticket.

        Args:
            ticket_id: GLPI ticket ID

        Returns:
            List of document info
        """
        params = {
            "criteria[0][field]": "items_id",
            "criteria[0][searchtype]": "equals",
            "criteria[0][value]": ticket_id,
            "criteria[1][link]": "AND",
            "criteria[1][field]": "itemtype",
            "criteria[1][searchtype]": "equals",
            "criteria[1][value]": "Ticket",
        }

        result = await self.glpi._request(
            "GET",
            "Document_Item",
            params=params,
        )

        if not result:
            return []

        # Get document details
        documents = []
        for item in result:
            doc_id = item.get("documents_id")
            if doc_id:
                try:
                    doc = await self.glpi._request("GET", f"Document/{doc_id}")
                    documents.append({
                        "id": doc["id"],
                        "name": doc.get("name", "Unknown"),
                        "filename": doc.get("filename", ""),
                        "mime": doc.get("mime", ""),
                        "size": doc.get("filesize", 0),
                        "date_creation": doc.get("date_creation"),
                    })
                except Exception:
                    pass

        return documents

    async def download_from_glpi(
        self,
        document_id: int,
    ) -> tuple[bytes, str, str]:
        """
        Download a document from GLPI.

        Args:
            document_id: GLPI document ID

        Returns:
            Tuple of (content bytes, filename, mime_type)
        """
        # Get document info
        doc = await self.glpi._request("GET", f"Document/{document_id}")

        filename = doc.get("filename", f"document_{document_id}")
        mime_type = doc.get("mime", "application/octet-stream")

        # Download content
        # GLPI provides document content via separate endpoint
        download_url = f"{self.glpi.base_url}/front/document.send.php?docid={document_id}"

        async with httpx.AsyncClient() as client:
            headers = {
                "App-Token": self.glpi.app_token,
                "Session-Token": self.glpi.session_token,
            }
            response = await client.get(download_url, headers=headers)

            if response.status_code != 200:
                raise AttachmentError(f"Failed to download document: {response.status_code}")

            return response.content, filename, mime_type

    def cleanup_old_files(self, max_age_hours: int = 24) -> int:
        """
        Clean up old temporary files.

        Args:
            max_age_hours: Maximum age of files to keep

        Returns:
            Number of files deleted
        """
        deleted = 0
        cutoff = datetime.utcnow() - timedelta(hours=max_age_hours)

        for file_path in self.storage_path.iterdir():
            if file_path.is_file():
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                if mtime < cutoff:
                    try:
                        file_path.unlink()
                        deleted += 1
                    except Exception as e:
                        logger.warning("Failed to delete temp file", path=str(file_path), error=str(e))

        logger.info("Cleaned up temp files", deleted=deleted)
        return deleted


class TeamsAttachmentHandler:
    """
    Handler for Teams attachment processing.

    Processes attachments from Teams messages and uploads to GLPI.
    """

    def __init__(self, attachment_service: AttachmentService):
        self.service = attachment_service

    async def process_message_attachments(
        self,
        attachments: List[Dict[str, Any]],
        ticket_id: int,
        auth_token: str,
    ) -> List[Dict[str, Any]]:
        """
        Process attachments from a Teams message.

        Args:
            attachments: List of Teams attachment objects
            ticket_id: Target GLPI ticket ID
            auth_token: Bot auth token for downloading

        Returns:
            List of uploaded document info
        """
        uploaded = []

        for attachment in attachments:
            content_type = attachment.get("contentType", "")

            # Skip non-file attachments (like hero cards)
            if not content_type.startswith("application/") and not content_type.startswith("image/"):
                continue

            try:
                filename = attachment.get("name", "attachment")
                content_url = attachment.get("contentUrl")

                if not content_url:
                    continue

                # Validate
                self.service.validate_file(
                    filename=filename,
                    file_size=attachment.get("contentSize", 0),
                )

                # Download from Teams
                file_path = await self.service.download_from_teams(
                    download_url=content_url,
                    filename=filename,
                    auth_token=auth_token,
                )

                # Upload to GLPI
                result = await self.service.upload_to_glpi(
                    file_path=file_path,
                    ticket_id=ticket_id,
                    filename=filename,
                )

                uploaded.append({
                    "filename": filename,
                    "glpi_document_id": result.get("id"),
                    "status": "success",
                })

            except AttachmentError as e:
                logger.warning(
                    "Attachment processing failed",
                    filename=attachment.get("name"),
                    error=str(e),
                )
                uploaded.append({
                    "filename": attachment.get("name", "unknown"),
                    "status": "error",
                    "error": str(e),
                })

            except Exception as e:
                logger.error(
                    "Unexpected attachment error",
                    filename=attachment.get("name"),
                    error=str(e),
                )
                uploaded.append({
                    "filename": attachment.get("name", "unknown"),
                    "status": "error",
                    "error": "Processing failed",
                })

        return uploaded

    def format_attachment_list_for_card(
        self,
        attachments: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Format attachment list for Adaptive Card display.
        """
        items = []

        for att in attachments:
            size_str = ""
            if att.get("size"):
                size_kb = att["size"] / 1024
                if size_kb > 1024:
                    size_str = f" ({size_kb/1024:.1f} MB)"
                else:
                    size_str = f" ({size_kb:.0f} KB)"

            items.append({
                "type": "TextBlock",
                "text": f"📎 {att['filename']}{size_str}",
                "size": "Small",
            })

        return items
