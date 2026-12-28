import time
import json
import logging
from uuid import UUID
from typing import Optional
from collections.abc import Iterator
from fastapi.encoders import jsonable_encoder
from app.database import engine
from app.repository.conversation import create as create_conversation
from app.repository.conversation import change as change_conversation
from app.repository.conversation import get_by_id as get_conversation_by_id
from app.repository.message import change as change_message
from app.repository.message import create as create_message
from app.repository.message import get as get_messages, get_by_id
from app.clients.ollama import OllamaMessage, generate_chat, stream_chat
from app.core.db import transaction_scope
from base64 import b64encode
from app.repository.image import attach_image_to_message

logger = logging.getLogger(__name__)


def create_sse_event(event: str, data: dict) -> str:
    encoded_data = json.dumps(jsonable_encoder(data))

    return (
        f"event: {event}\n"
        f"data: {encoded_data}\n\n"
    )


def create_tool_activity_event(message_id: UUID, chunk: dict) -> str:
    return create_sse_event("tool", {
        "message_id": message_id,
        "id": chunk["id"],
        "name": chunk["name"],
        "status": chunk["status"],
    })

def ollama_user_message(content: str, image_bytes: Optional[bytes]) -> OllamaMessage:
    message: OllamaMessage = {"role": "user", "content": content}

    if image_bytes is not None:
        message["images"] = [b64encode(image_bytes).decode("ascii")]

    return message


def start_conversation(
    user_id: UUID,
    content: str,
    model: str,
):
    ass_title_res = generate_chat(
        model=model,
        messages=[
            {
                "role": "user",
                "content": (
                    "Create a short title for the following conversation. "
                    "Return only the title, without Markdown, quotes, labels, "
                    "explanations, or emojis. Keep it under 80 characters.\n\n"
                    f"User message: {content}"
                )
            }
        ]
    )

    # Model output cannot be trusted to follow the requested length, so enforce
    # the database limit before inserting it into conversations.title.
    conversation_title = " ".join(ass_title_res["content"].split()).strip()[:200]

    ass_res = generate_chat(
        model=model,
        messages=[
            {
                "role": "user",
                "content": content
            }
        ]
    )

    with transaction_scope() as connection:
        conversation = create_conversation(
            user_id=user_id,
            title=conversation_title or content[:200],
            model=model,
            connection=connection
        )

        user_message = create_message(
            conversation_id=conversation["id"],
            role="user",
            content=content,
            model=model,
            tokens=ass_res["prompt_tokens"],
            connection=connection
        )

        assistant_message = create_message(
            conversation_id=conversation["id"],
            role="assistant",
            content=ass_res["content"],
            model=model,
            tokens=ass_res["completion_tokens"],
            execution_time=ass_res["execution_time"],
            connection=connection
        )

        return {
            "conversation": conversation,
            "user_message": user_message,
            "assistant_message": assistant_message
        }


def generate_conversation_title(content: str, model: str) -> str:
    title_result = generate_chat(
        model=model,
        messages=[{
            "role": "user",
            "content": (
                "Create a short title for the following conversation. "
                "Return only the title, without Markdown, quotes, labels, "
                "explanations, or emojis. Keep it under 80 characters.\n\n"
                f"User message: {content[:2000]}"
            ),
        }],
    )
    return " ".join(title_result["content"].split()).strip(' "`')[:80]


def stream_start_conversation(
    user_id: UUID,
    content: str,
    model: str,
    think: Optional[bool] = None,
    image_id: Optional[UUID] = None,
) -> Iterator[str]:
    initial_title = " ".join(content.split())[:80] or "New conversation"
    image_bytes = None
    with transaction_scope() as connection:
        conversation = create_conversation(
            user_id=user_id,
            title=initial_title,
            model=model,
            connection=connection,
        )
        user_message = create_message(
            conversation_id=conversation["id"],
            role="user",
            content=content,
            model=model,
            tokens=0,
            status="completed",
            connection=connection,
        )
        if image_id is not None:
            image_bytes = attach_image_to_message(
                image_id=image_id,
                user_id=user_id,
                message_id=user_message["id"],
                connection=connection,
            )
        assistant_message = create_message(
            conversation_id=conversation["id"],
            role="assistant",
            content="",
            model=model,
            tokens=0,
            status="streaming",
            connection=connection,
        )

    yield create_sse_event("start", {
        "conversation": conversation,
        "user_message": user_message,
        "assistant_message": assistant_message,
    })

    complete_content = ""
    prompt_tokens = 0
    completion_tokens = 0
    started_at = time.perf_counter()

    try:
        for chunk in stream_chat(
            model=model,
            messages=[ollama_user_message(content, image_bytes)],
            user_id=user_id,
            conversation_id=conversation["id"],
            think=think,
        ):
            if chunk["type"] == "content":
                complete_content += chunk["content"]
                yield create_sse_event("content", {
                    "message_id": assistant_message["id"],
                    "content": chunk["content"],
                })
            elif chunk["type"] == "command_approval_required":
                yield create_sse_event("command_approval_required", {
                    key: value for key, value in chunk.items() if key != "type"
                })
            elif chunk["type"] == "tool":
                yield create_tool_activity_event(assistant_message["id"], chunk)
            elif chunk["type"] == "done":
                prompt_tokens = chunk.get("prompt_tokens", 0)
                completion_tokens = chunk.get("completion_tokens", 0)

        with transaction_scope() as connection:
            updated_user_message = change_message(
                id=user_message["id"], tokens=prompt_tokens, connection=connection
            )
            updated_assistant_message = change_message(
                id=assistant_message["id"],
                content=complete_content,
                model=model,
                tokens=completion_tokens,
                execution_time=time.perf_counter() - started_at,
                status="completed",
                connection=connection,
            )
    except GeneratorExit:
        change_message(id=assistant_message["id"], content=complete_content, status="cancelled")
        raise
    except Exception:
        change_message(id=assistant_message["id"], content=complete_content, status="failed")
        yield create_sse_event("error", {
            "message_id": assistant_message["id"],
            "message": "Assistant response generation failed.",
        })
        raise

    yield create_sse_event("done", {
        "conversation": conversation,
        "user_message": updated_user_message,
        "assistant_message": updated_assistant_message,
    })

    if not complete_content.strip():
        return
    try:
        title = generate_conversation_title(content, model)
        if title and title != initial_title:
            updated = change_conversation(
                id=conversation["id"], user_id=user_id,
                title=title, expected_title=initial_title,
            )
            if updated is not None:
                yield create_sse_event("title", {"conversation_id": updated["id"], "title": updated["title"]})
    except Exception:
        logger.exception("Could not generate a title for conversation %s", conversation["id"])


def regenerate_message(
    message_id: UUID,
    model: str
):
    message = get_by_id(message_id)

    if message is None:
        raise ValueError("Message not found")

    if message["role"] != "assistant":
        raise ValueError("Only assistant messages can be regenerated")
    
    ass_res = generate_chat(
        model=model,
        messages=[
            {
                "role": "assistant",
                "content": message["content"]
            },
            {
                "role": "user",
                "content": (
                    "Regenerate your previous response with a fresh, clear answer. "
                    "Do not mention the previous response or this instruction."
                )
            }
        ]
    )

    assistant_message = change_message(
        id=message_id,
        content=ass_res["content"],
        model=model,
        tokens=ass_res["completion_tokens"],
        execution_time=ass_res["execution_time"]
    )

    return {
        "assistant_message": assistant_message
    }


def stream_regenerate_message(
    message_id: UUID, model: str, user_id: UUID, think: Optional[bool] = None,
) -> Iterator[str]:
    message = get_by_id(message_id)
    if message is None:
        raise ValueError("Message not found")
    if message["role"] != "assistant":
        raise ValueError("Only assistant messages can be regenerated")

    previous_content = message["content"]
    streaming_message = change_message(
        id=message_id,
        content="",
        model=model,
        tokens=0,
        execution_time=0,
        status="streaming",
    )
    yield create_sse_event("start", {"assistant_message": streaming_message})

    complete_content = ""
    completion_tokens = 0
    started_at = time.perf_counter()
    regeneration_context = [
        {"role": "assistant", "content": previous_content},
        {
            "role": "user",
            "content": (
                "Regenerate your previous response with a fresh, clear answer. "
                "Do not mention the previous response or this instruction."
            ),
        },
    ]

    try:
        for chunk in stream_chat(
            model=model,
            messages=regeneration_context,
            user_id=user_id,
            conversation_id=message["conversation_id"],
            think=think,
        ):
            if chunk["type"] == "content":
                complete_content += chunk["content"]
                yield create_sse_event("content", {
                    "message_id": message_id,
                    "content": chunk["content"],
                })
            elif chunk["type"] == "command_approval_required":
                yield create_sse_event("command_approval_required", {
                    key: value for key, value in chunk.items() if key != "type"
                })
            elif chunk["type"] == "tool":
                yield create_tool_activity_event(message_id, chunk)
            elif chunk["type"] == "done":
                completion_tokens = chunk.get("completion_tokens", 0)

        updated_message = change_message(
            id=message_id,
            content=complete_content,
            model=model,
            tokens=completion_tokens,
            execution_time=time.perf_counter() - started_at,
            status="completed",
        )
        yield create_sse_event("done", {"assistant_message": updated_message})
    except GeneratorExit:
        change_message(id=message_id, content=complete_content, status="cancelled")
        raise
    except Exception:
        change_message(id=message_id, content=complete_content, status="failed")
        yield create_sse_event("error", {
            "message_id": message_id,
            "message": "Assistant response regeneration failed.",
        })
        raise
    

def next_message(
    conversation_id: UUID,
    content: str,
    model: str,
):
    old_messages=get_messages(conversation_id=conversation_id, page=1, limit=20)["items"]
    messages = [
        {
            "role": message["role"],
            "content": message["content"],
        }
        for message in reversed(old_messages)
    ]
    messages.append({ "role": "user", "content": content })

    ass_res = generate_chat(
        model=model,
        messages=messages
    )

    with transaction_scope() as connection:

        user_message = create_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
            model=model,
            tokens=ass_res["prompt_tokens"],
            connection=connection,
        )

        assistant_message = create_message(
            conversation_id=conversation_id,
            role="assistant",
            content=ass_res["content"],
            model=model,
            tokens=ass_res["completion_tokens"],
            execution_time=ass_res["execution_time"],
            connection=connection,
        )

        return {
            "user_message": user_message,
            "assistant_message": assistant_message
        }


def list_messages(
    conversation_id: UUID,
    page: int = 1,
    limit: int = 100,
):
    return get_messages(
        conversation_id=conversation_id,
        page=page,
        limit=limit,
    )

def stream_message(
    conversation_id: UUID,
    content: str,
    model: str,
    user_id: UUID,
    think: Optional[bool] = None,
    image_id: Optional[UUID] = None,
) -> Iterator[str]:
    old_messages = get_messages(conversation_id=conversation_id, page=1, limit=20)["items"]
    image_bytes = None
    ollama_messages: list[OllamaMessage] = [
        {
            "role": message["role"],
            "content": message["content"],
        }
        for message in reversed(old_messages)
    ]

    with transaction_scope() as connection:
        user_message = create_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
            model=model,
            tokens=0,
            status="completed",
            connection=connection,
        )
        if image_id is not None:
            image_bytes = attach_image_to_message(
                image_id=image_id,
                user_id=user_id,
                message_id=user_message["id"],
                connection=connection,
            )

        assistant_message = create_message(
            conversation_id=conversation_id,
            role="assistant",
            content="",
            model=model,
            tokens=0,
            status="streaming",
            connection=connection,
        )

    ollama_messages.append(ollama_user_message(content, image_bytes))

    yield create_sse_event(
        event="start",
        data={
            "user_message": user_message,
            "assistant_message": assistant_message,
        },
    )

    complete_content = ""
    prompt_tokens = 0
    completion_tokens = 0
    started_at = time.perf_counter()

    try:
        for chunk in stream_chat(
            model=model,
            messages=ollama_messages,
            user_id=user_id,
            conversation_id=conversation_id,
            think=think,
        ):
            if chunk["type"] == "content":
                chunk_content = chunk["content"]
                complete_content += chunk_content

                yield create_sse_event(
                    event="content",
                    data={
                        "message_id": assistant_message["id"],
                        "content": chunk_content,
                    },
                )

            elif chunk["type"] == "command_approval_required":
                yield create_sse_event("command_approval_required", {
                    key: value for key, value in chunk.items() if key != "type"
                })
            elif chunk["type"] == "tool":
                yield create_tool_activity_event(assistant_message["id"], chunk)
            elif chunk["type"] == "done":
                prompt_tokens = chunk.get("prompt_tokens", 0)
                completion_tokens = chunk.get("completion_tokens", 0)

        execution_time = time.perf_counter() - started_at

        # Update both rows together when generation succeeds.
        with transaction_scope() as connection:
            updated_user_message = change_message(
                id=user_message["id"],
                tokens=prompt_tokens,
                connection=connection,
            )

            updated_assistant_message = change_message(
                id=assistant_message["id"],
                content=complete_content,
                model=model,
                tokens=completion_tokens,
                execution_time=execution_time,
                status="completed",
                connection=connection,
            )

        yield create_sse_event(
            event="done",
            data={
                "user_message": updated_user_message,
                "assistant_message": updated_assistant_message,
            },
        )

    except GeneratorExit:
        # The browser disconnected or stopped generation.
        change_message(
            id=assistant_message["id"],
            content=complete_content,
            status="cancelled",
        )
        raise

    except Exception as error:
        change_message(
            id=assistant_message["id"],
            content=complete_content,
            status="failed",
        )

        yield create_sse_event(
            event="error",
            data={
                "message_id": assistant_message["id"],
                "message": "Assistant response generation failed.",
            },
        )

        raise error
