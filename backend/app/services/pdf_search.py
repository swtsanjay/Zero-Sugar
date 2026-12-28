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
