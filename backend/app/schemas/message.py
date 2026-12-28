from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, field_validator
from app.schemas.conversation import PaginationResponse

class MessageCreate(BaseModel):
    content: str = Field(min_length=1)
    model: str = Field(min_length=1, max_length=100)
    think: Optional[StrictBool] = None
    image_id: Optional[UUID] = None

    @field_validator("content", mode="before")
    @classmethod
    def validate_content(cls, value):
        if isinstance(value, str):
            value = value.strip()

            if not value:
                raise ValueError("Content cannot be empty or whitespace.")

        return value


class MessageRegenerate(BaseModel):
    model: str = Field(min_length=1, max_length=100)
    think: Optional[StrictBool] = None



class Message(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    sequence_number: int
    execution_time: int
    status: str
    model: Optional[str] = None
    tokens: Optional[int] = None
    image_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime


class Conversation(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    model: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None


class StartConversationResponse(BaseModel):
    conversation: Conversation
    user_message: Message
    assistant_message: Message

class NextMessageResponse(BaseModel):
    user_message: Message
    assistant_message: Message

class RegeneratedMessageResponse(BaseModel):
    assistant_message: Message


class MessageListResponse(BaseModel):
    items: list[Message]
    pagination: PaginationResponse


class CommandDecision(BaseModel):
    proposal_id: UUID
    approved: StrictBool
