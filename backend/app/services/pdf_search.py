from typing import Optional
from unicodedata import category
from uuid import UUID

from sqlalchemy import select

from app.core.db import transaction_scope
from app.models.conversation import ConversationTable
from app.models.pdf_attachment import PdfAttachment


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

    terms = search_terms(query)
    if not terms:
        raise ValueError("Search with a specific name, topic, or phrase.")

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
        return {"passages": [], "message": "No PDF is attached to this conversation."}

    matches = []
    for page in attachment["pages"]:
        words = page["text"].split()

        for start in range(0, len(words), PASSAGE_STEP):
            passage = " ".join(words[start:start + PASSAGE_WORDS])
            score = len(terms & search_terms(passage))
            if score:
                matches.append((score, page["page"], start, passage))

            if start + PASSAGE_WORDS >= len(words):
                break

    matches.sort(key=lambda match: (-match[0], match[1], match[2]))
    return {
        "filename": attachment["filename"],
        "passages": [
            {
                "page": page_number,
                "text": passage,
                "citation": f"[p. {page_number}]",
            }
            for _, page_number, _, passage in matches[:limit]
        ],
    }