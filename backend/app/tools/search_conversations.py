from typing import Optional
from uuid import UUID

from app.repository.conversation import search


TOOL = {
    "type": "function",
    "function": {
        "name": "search_conversations",
        "description": (
            "Find the signed-in user's past conversations by literal phrases in titles or messages. "
            "For broad topics, pass related_queries with likely names, roles, or synonyms. "
            "For example, for Indian government officials, try Narendra Modi, prime minister, "
            "and cabinet minister. Review messages from promising matches before answering. "
            "If results are empty, try different terms before concluding. Returns IDs, titles, dates, and links. "
            "Use the returned URLs when linking to matches."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 100},
                "related_queries": {
                    "type": "array", "maxItems": 5,
                    "items": {"type": "string", "minLength": 1, "maxLength": 100},
                    "description": "Alternative literal phrases. A match on any phrase qualifies.",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}


def search_conversations(
    query: str,
    limit: int = 5,
    related_queries: Optional[list[str]] = None,
    *,
    user_id: UUID,
    conversation_id: Optional[UUID],
) -> dict:
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 100:
        raise ValueError("Provide a search phrase between 1 and 100 characters.")
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Limit must be an integer from 1 to 10.")

    terms = [query.strip()]
    if related_queries is not None:
        if not isinstance(related_queries, list) or len(related_queries) > 5:
            raise ValueError("Provide up to five related search phrases.")
        for phrase in related_queries:
            if not isinstance(phrase, str) or not 0 < len(phrase.strip()) <= 100:
                raise ValueError("Related search phrases must be between 1 and 100 characters.")
            if phrase.strip().casefold() not in {term.casefold() for term in terms}:
                terms.append(phrase.strip())

    matches = search(
        user_id, terms[0], limit, exclude_conversation_id=conversation_id, related_terms=tuple(terms[1:]),
    )
    return {"conversations": [
        {
            "conversation_id": str(match["id"]),
            "title": match["title"],
            "url": f'/chat/{match["id"]}',
            "updated_at": match["updated_at"].isoformat(),
        }
        for match in matches
    ]}
