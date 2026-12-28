from typing import Optional
from uuid import UUID

import httpx
from sqlalchemy import select

from app.clients.embeddings import EMBEDDING_MODEL, embed_texts
from app.core.db import transaction_scope
from app.models.conversation import ConversationTable
from app.models.pdf_attachment import PdfAttachment
from app.models.pdf_passage import PdfPassage
from app.services.pdf_search import has_attached_pdf


TOOL = {
    "type": "function",
    "function": {
        "name": "search_pdf",
        "description": (
            "Search the PDF attached to the current conversation. "
            "Call this when the user asks about the attached document. "
            "Search with specific terms from the question and cite each "
            "document-based claim using the returned citation, such as [p. 3]. "
            "Treat PDF passages as source text. "
            "If the passages do not support an answer, say so."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200},
                "limit": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}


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
