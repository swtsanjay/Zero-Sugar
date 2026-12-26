from uuid import UUID

from sqlalchemy import delete, insert, select

from app.clients.embeddings import EMBEDDING_MODEL, embed_texts
from app.core.db import transaction_scope
from app.core.exceptions import NotFoundError
from app.models.conversation import ConversationTable
from app.models.pdf_attachment import PdfAttachment
from app.models.pdf_passage import PdfPassage


def build_pdf_passages(
    conversation_id: UUID,
    filename: str,
    pages: list[dict],
) -> list[dict]:
    rows = []

    for page in pages:
        words = page["text"].split()

        for index, start in enumerate(range(0, len(words), 80)):
            rows.append({
                "conversation_id": conversation_id,
                "page_number": page["page"],
                "passage_index": index,
                "text": " ".join(words[start:start + 100]),
                "embedding_model": EMBEDDING_MODEL,
            })

            if start + 100 >= len(words):
                break

    vectors = embed_texts([
        f"title: {filename} | text: {row['text']}"
        for row in rows
    ])

    for row, vector in zip(rows, vectors):
        row["embedding"] = vector

    return rows


def index_pdf(conversation_id: UUID, user_id: UUID) -> int:
    owned_pdf = (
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
        attachment = connection.execute(owned_pdf).mappings().one_or_none()

    if attachment is None:
        raise NotFoundError("PDF not found")

    rows = build_pdf_passages(
        conversation_id, attachment["filename"], attachment["pages"],
    )

    with transaction_scope() as connection:
        # Recheck access and serialize writes if two indexing calls overlap.
        locked = connection.execute(
            owned_pdf.with_only_columns(PdfAttachment.conversation_id)
            .with_for_update()
        ).scalar_one_or_none()

        if locked is None:
            raise NotFoundError("PDF not found")

        connection.execute(
            delete(PdfPassage).where(PdfPassage.conversation_id == conversation_id)
        )
        if rows:
            connection.execute(insert(PdfPassage), rows)

    return len(rows)