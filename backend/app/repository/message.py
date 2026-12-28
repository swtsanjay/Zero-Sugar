from __future__ import annotations

from typing import Optional
from uuid import UUID
from sqlalchemy import insert, select, update, delete, func
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from app.models.message import MessageTable
from app.models.conversation import ConversationTable
from app.core.db import paginate, transaction_scope
from app.models.image_attachment import ImageAttachment


def create(
        conversation_id: UUID, 
        role: str, 
        content: str, 
        model: str, 
        execution_time: int = 0,
        tokens: int = 0,
        status: str = "pending",
        connection: Optional[Connection] = None
    ):
    try:
        with transaction_scope(connection) as active_connection:
            next_sequence_query = select(
                func.coalesce(
                    func.max(MessageTable.sequence_number),
                    0,
                ) + 1
            ).where(MessageTable.conversation_id == conversation_id)

            next_sequence_number = active_connection.execute(
                next_sequence_query
            ).scalar_one()

            query = insert(MessageTable).values(
                conversation_id=conversation_id,
                role=role,
                content=content,
                sequence_number=next_sequence_number,
                execution_time=execution_time,
                model=model,
                tokens=tokens,
                status=status,
            ).returning(MessageTable)

            return active_connection.execute(query).mappings().one()

    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def change(
        id: UUID, 
        conversation_id: UUID = None, 
        role: str = None, 
        content: str = None, 
        sequence_number: int = None, 
        execution_time: int = None,
        model: str = None, 
        tokens: int = None,
        status: str = None,
        connection: Optional[Connection] = None
    ):
    try:
        query = (
            update(MessageTable)
            .where(MessageTable.id == id)
            .returning(MessageTable)
        )
        if conversation_id is not None:
            query = query.values(conversation_id = conversation_id)
        if role is not None:
            query = query.values(role = role)
        if content is not None:
            query = query.values(content = content)
        if sequence_number is not None:
            query = query.values(sequence_number = sequence_number)
        if execution_time is not None:
            query = query.values(execution_time = execution_time)
        if model is not None:
            query = query.values(model = model)
        if tokens is not None:
            query = query.values(tokens = tokens)
        if status is not None:
            query = query.values(status = status)
        
        with transaction_scope(connection) as active_connection:
            return active_connection.execute(query).mappings().one_or_none()

    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def get_by_id(message_id: UUID = None, connection: Optional[Connection] = None):
    try:
        query = (
            select(MessageTable)
            .where(MessageTable.deleted_at.is_(None))
            .where(MessageTable.id == message_id)
        )
    
        with transaction_scope(connection) as connection:
            return connection.execute(query).mappings().one_or_none()
    
    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def get(conversation_id: UUID = None, page: int = 1, limit: int = 20, all: bool = False, connection: Optional[Connection] = None):
    try:
        query = (
            select(MessageTable, ImageAttachment.id.label("image_id"))
            .select_from(MessageTable)
            .outerjoin(
                ImageAttachment,
                ImageAttachment.message_id == MessageTable.id,
            )
            .where(MessageTable.deleted_at.is_(None))
            .order_by(MessageTable.sequence_number.desc())
        )
    
        if conversation_id is not None:
            query = query.where(MessageTable.conversation_id == conversation_id)
    
        return paginate(
            query,
            {"page": page, "limit": limit},
            connection,
            all = all
        )
    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def get_owned_conversation_messages(conversation_id: UUID, user_id: UUID, limit: int):
    # The outer join distinguishes an empty owned chat from a missing or inaccessible chat.
    query = (
        select(MessageTable.role, func.substr(MessageTable.content, 1, 4000).label("content"))
        .select_from(ConversationTable)
        .outerjoin(
            MessageTable,
            (MessageTable.conversation_id == ConversationTable.id)
            & MessageTable.deleted_at.is_(None),
        )
        .where(
            ConversationTable.id == conversation_id,
            ConversationTable.user_id == user_id,
            ConversationTable.deleted_at.is_(None),
        )
        .order_by(MessageTable.sequence_number.desc())
        .limit(limit)
    )
    with transaction_scope() as connection:
        return connection.execute(query).mappings().all()


def remove(id: Optional[UUID] = None, conversation_id: Optional[UUID] = None, connection: Optional[Connection] = None) -> list[UUID]:
    if id is None and conversation_id is None:
        raise ValueError("Either id or conversation_id is required")

    try:
        query = delete(MessageTable).returning(MessageTable.id)

        if id is not None:
            query = query.where(MessageTable.id == id)

        if conversation_id is not None:
            query = query.where(MessageTable.conversation_id == conversation_id)

        with transaction_scope(connection) as active_connection:
            return list(active_connection.execute(query).scalars().all())

    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)
