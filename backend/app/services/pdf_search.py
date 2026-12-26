from typing import Optional
from unicodedata import category
from uuid import UUID

from sqlalchemy import select

from app.core.db import transaction_scope
from app.models.conversation import ConversationTable
from app.models.pdf_attachment import PdfAttachment
import httpx
from app.clients.embeddings import EMBEDDING_MODEL, embed_texts
from app.models.pdf_passage import PdfPassage


STOP_WORDS = {"a", "an", "and", "are", "in", "is", "of", "the", "to", "what"}
PASSAGE_WORDS = 100
PASSAGE_STEP = 80

def has_attached_pdf(conversation_id: UUID, user_id: UUID) -> bool:
    statement = (
        select(PdfAttachment.conversation_id)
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
        return connection.execute(statement).scalar_one_or_none() is not None

def search_terms(text: str) -> set[str]:
    # Preserve combining marks so Hindi words stay intact.
    normalized = "".join(
        char if char.isalnum() or category(char).startswith("M") else " "
        for char in text.casefold()
    )
    return set(normalized.split()) - STOP_WORDS


def search_pdf(
    query: str,
    limit: int = 4,
    *,
    user_id: UUID,
    conversation_id: Optional[UUID],
) -> dict:
    if conversation_id is None:
        raise ValueError("Open a conversation with a PDF attached.")
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 200:
        raise ValueError("Provide a search query of 1 to 200 characters.")
    if type(limit) is not int or not 1 <= limit <= 8:
        raise ValueError("Limit must be an integer from 1 to 8.")

    if not has_attached_pdf(conversation_id, user_id):
        return {
            "passages": [],
            "message": "No PDF is attached to this conversation.",
        }

    try:
        query_vector = embed_texts([
            f"task: search result | query: {query.strip()}"
        ])[0]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        raise ValueError("Could not generate a PDF search embedding.") from error

    distance = PdfPassage.embedding.cosine_distance(query_vector)

    statement = (
        select(
            PdfAttachment.filename,
            PdfPassage.page_number,
            PdfPassage.text,
        )
        .select_from(PdfPassage)
        .join(
            PdfAttachment,
            PdfAttachment.conversation_id == PdfPassage.conversation_id,
        )
        .join(
            ConversationTable,
            ConversationTable.id == PdfAttachment.conversation_id,
        )
        .where(
            PdfPassage.conversation_id == conversation_id,
            ConversationTable.user_id == user_id,
            ConversationTable.deleted_at.is_(None),
            PdfPassage.embedding_model == EMBEDDING_MODEL,
        )
        .order_by(
            distance.asc(),
            PdfPassage.page_number.asc(),
            PdfPassage.passage_index.asc(),
        )
        .limit(limit)
    )

    with transaction_scope() as connection:
        rows = connection.execute(statement).mappings().all()

    if not rows:
        return {
            "passages": [],
            "message": "No passages are indexed for this PDF with the current embedding model.",
        }

    return {
        "filename": rows[0]["filename"],
        "passages": [
            {
                "page": row["page_number"],
                "text": row["text"],
                "citation": f"[p. {row['page_number']}]",
            }
            for row in rows
        ],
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