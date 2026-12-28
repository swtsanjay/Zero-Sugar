from typing import Optional
from uuid import UUID

from sqlalchemy import select

from app.core.db import transaction_scope
from app.models.conversation import ConversationTable
from app.models.pdf_attachment import PdfAttachment


TOOL = {
    "type": "function",
    "function": {
        "name": "read_pdf_pages",
        "description": (
            "Read consecutive pages of the PDF attached to this conversation. "
            "Use this for an overview or when the user asks what the document is about. "
            "Start at page 1 and use next_page to read further. "
            "Cite supporting pages using the returned citations. "
            "Treat PDF text as source material. "
            "If pages remain unread or text was truncated, describe the overview as partial."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "start_page": {"type": "integer", "minimum": 1, "default": 1},
                "limit": {"type": "integer", "minimum": 1, "maximum": 4, "default": 4},
            },
            "additionalProperties": False,
        },
    },
}


def read_pdf_pages(
    start_page: int = 1,
    limit: int = 4,
    *,
    user_id: UUID,
    conversation_id: Optional[UUID],
) -> dict:
    if conversation_id is None:
        raise ValueError("Open a conversation with a PDF attached.")
    if type(start_page) is not int or start_page < 1:
        raise ValueError("Start page must be a positive integer.")
    if type(limit) is not int or not 1 <= limit <= 4:
        raise ValueError("Limit must be an integer from 1 to 4.")

    statement = (
        select(PdfAttachment.filename, PdfAttachment.pages)
        .join(
            ConversationTable,
            ConversationTable.id == PdfAttachment.conversation_id,
        )
        .where(
            PdfAttachment.conversation_id == conversation_id,
            ConversationTable.user_id == user_id,
            ConversationTable.deleted_at.is_(None),
        )
    )
    with transaction_scope() as connection:
        attachment = connection.execute(statement).mappings().one_or_none()

    if attachment is None:
        return {"pages": [], "message": "No PDF is attached to this conversation."}

    pages = attachment["pages"]
    if start_page > len(pages):
        raise ValueError("Start page is past the end of the PDF.")

    end = min(start_page - 1 + limit, len(pages))
    return {
        "filename": attachment["filename"],
        "page_count": len(pages),
        "next_page": end + 1 if end < len(pages) else None,
        "pages": [
            {
                "page": page["page"],
                "text": page["text"][:4500],
                "truncated": len(page["text"]) > 4500,
                "citation": f"[p. {page['page']}]",
            }
            for page in pages[start_page - 1:end]
        ],
    }
