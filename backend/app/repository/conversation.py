from __future__ import annotations

from typing import Optional
from uuid import UUID
from sqlalchemy import insert, or_, select, update, delete
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from app.models.conversation import ConversationTable
from app.models.message import MessageTable
from app.core.db import paginate, transaction_scope

def get_by_id(
    id: UUID,
    user_id: UUID = None,
    connection: Optional[Connection] = None,
):
    try:
        query = select(ConversationTable).where(
            ConversationTable.id == id,
            ConversationTable.deleted_at.is_(None)
        )

        if user_id is not None:
            query = query.where(ConversationTable.user_id == user_id)

        with transaction_scope(connection) as active_connection:
            return active_connection.execute(query).mappings().one_or_none()
    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def create(
    user_id: UUID,
    title: str,
    model: str,
    connection: Optional[Connection] = None,
):
    try:
        query = insert(ConversationTable).values(user_id = user_id, title = title, model = model).returning(ConversationTable)
        with transaction_scope(connection) as active_connection:
            return active_connection.execute(query).mappings().one()

    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def change(
    id: UUID,
    user_id: Optional[UUID] = None,
    title: Optional[str] = None,
    model: Optional[str] = None,
    connection: Optional[Connection] = None,
    *,
    expected_title: Optional[str] = None,
):
    try:
        query = (
            update(ConversationTable)
            .where(ConversationTable.id == id, ConversationTable.deleted_at.is_(None))
            .returning(ConversationTable)
        )
        if user_id is not None:
            query = query.where(ConversationTable.user_id == user_id)
        if expected_title is not None:
            query = query.where(ConversationTable.title == expected_title)
        if title is not None:
            query = query.values(title = title)
        if model is not None:
            query = query.values(model = model)

        with transaction_scope(connection) as active_connection:
            return active_connection.execute(query).mappings().one_or_none()

    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def get(
    user_id: Optional[UUID] = None,
    page: int = 1,
    limit: int = 20,
    connection: Optional[Connection] = None,
):
    try:
        query = (
            select(ConversationTable)
            .where(ConversationTable.deleted_at.is_(None))
            .order_by(ConversationTable.updated_at.desc())
        )
    
        if user_id is not None:
            query = query.where(ConversationTable.user_id == user_id)
    
        return paginate(
            query,
            {"page": page, "limit": limit},
            connection,
        )
    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)

def search(
    user_id: UUID,
    keyword: str,
    limit: int,
    exclude_conversation_id: Optional[UUID] = None,
    *,
    related_terms: tuple[str, ...] = (),
):
    terms = (keyword, *related_terms)
    matching_message = select(MessageTable.id).where(
        MessageTable.conversation_id == ConversationTable.id,
        MessageTable.deleted_at.is_(None),
        or_(*(MessageTable.content.icontains(term, autoescape=True) for term in terms)),
    ).exists()
    query = select(
        ConversationTable.id, ConversationTable.title, ConversationTable.updated_at,
    ).where(
        ConversationTable.user_id == user_id,
        ConversationTable.deleted_at.is_(None),
        or_(matching_message, *(ConversationTable.title.icontains(term, autoescape=True) for term in terms)),
    )
    if exclude_conversation_id is not None:
        query = query.where(ConversationTable.id != exclude_conversation_id)

    query = query.order_by(ConversationTable.updated_at.desc(), ConversationTable.id).limit(limit)
    with transaction_scope() as connection:
        return connection.execute(query).mappings().all()


def remove(
    id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
    connection: Optional[Connection] = None,
) -> list[UUID]:
    if id is None and user_id is None:
        raise ValueError("Either id or user_id is required")

    try:
        query = delete(ConversationTable).returning(ConversationTable.id)

        if id is not None:
            query = query.where(ConversationTable.id == id)

        if user_id is not None:
            query = query.where(ConversationTable.user_id == user_id)

        with transaction_scope(connection) as active_connection:
            return active_connection.execute(query).scalars().all()

    except SQLAlchemyError as e:
        raise SQLAlchemyError(e)
