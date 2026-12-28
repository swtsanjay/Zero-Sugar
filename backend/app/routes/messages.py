from fastapi import APIRouter, Depends, Query
from app.schemas.message import CommandDecision, MessageCreate, MessageListResponse, MessageRegenerate, StartConversationResponse, NextMessageResponse, RegeneratedMessageResponse
from app.core.exceptions import NotFoundError
from app.dependencies.auth import verify_token
from app.repository.conversation import get_by_id as get_conversation
from app.repository.message import get_by_id as get_message
from app.services.chat import list_messages, stream_message, stream_regenerate_message, stream_start_conversation
from app.core.responses import ApiResponse, success_response
from fastapi.responses import JSONResponse, StreamingResponse
from app.services.command_approvals import execute_proposal, take_proposal
from typing import Annotated, Union
from uuid import UUID
from fastapi import HTTPException
from app.repository.image import require_pending_image

router = APIRouter(
    prefix="/message",
    tags=["Message"],
    dependencies=[Depends(verify_token)],
)

CurrentUserId = Annotated[UUID, Depends(verify_token)]

def validate_message_image(data: MessageCreate, user_id: UUID) -> None:
    if data.image_id is None:
        return
    if data.model != "qwen3.6:27b-coding":
        raise HTTPException(422, "Select qwen3.6:27b-coding to send an image.")
    require_pending_image(data.image_id, user_id)


def require_conversation_owner(conversation_id: UUID, user_id: UUID) -> None:
    if get_conversation(conversation_id, user_id=user_id) is None:
        raise NotFoundError("Conversation not found")


@router.post('/start-conversation', status_code=201)
def create_message(data: MessageCreate, user_id: CurrentUserId):
    validate_message_image(data, user_id)
    return StreamingResponse(
        stream_start_conversation(
            user_id=user_id,
            content=data.content,
            model=data.model,
            think=data.think,
            image_id=data.image_id,
        ),
        media_type="text/event-stream",
    )

@router.post('/{conversation_id}', response_model=NextMessageResponse, status_code=201)
def create_next_message(conversation_id: UUID, data: Union[MessageCreate, CommandDecision], user_id: CurrentUserId):
    require_conversation_owner(conversation_id, user_id)
    if isinstance(data, CommandDecision):
        proposal = take_proposal(data.proposal_id, user_id, conversation_id)
        if proposal is None:
            raise HTTPException(404, "Command proposal expired or was already handled.")
        if not data.approved:
            return JSONResponse({"status": "cancelled"})
        try:
            result = execute_proposal(proposal, user_id)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except OSError as error:
            raise HTTPException(503, "The local command runner is unavailable.") from error
        return JSONResponse({"status": "completed", **result})
    validate_message_image(data, user_id)
    return StreamingResponse(
        stream_message(
            conversation_id=conversation_id,
            content=data.content,
            model=data.model,
            user_id=user_id,
            think=data.think,
            image_id=data.image_id,
        ),
        media_type="text/event-stream",
    )

@router.post('/regenerate/{message_id}', status_code=201)
def regenerate_assistant_message(message_id: UUID, data: MessageRegenerate, user_id: CurrentUserId):
    message = get_message(message_id)
    if message is None:
        raise NotFoundError("Message not found")
    require_conversation_owner(message["conversation_id"], user_id)
    return StreamingResponse(
        stream_regenerate_message(message_id=message_id, model=data.model, user_id=user_id, think=data.think),
        media_type="text/event-stream",
    )


@router.get('/{conversation_id}', response_model=ApiResponse[MessageListResponse])
def get_conversation_messages(
    conversation_id: UUID,
    user_id: CurrentUserId,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=100, ge=1, le=100),
):
    require_conversation_owner(conversation_id, user_id)
    return success_response(
        data=list_messages(
            conversation_id=conversation_id,
            page=page,
            limit=limit,
        ),
        message="Messages fetched successfully",
    )
