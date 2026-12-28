from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.engine import Connection

from app.core.db import transaction_scope
from app.core.exceptions import NotFoundError
from app.models.image_attachment import ImageAttachment


def require_pending_image(image_id: UUID, user_id: UUID) -> None:
    statement = select(ImageAttachment.id).where(
        ImageAttachment.id == image_id,
        ImageAttachment.user_id == user_id,
        ImageAttachment.message_id.is_(None),
    )
    with transaction_scope() as connection:
        if connection.execute(statement).scalar_one_or_none() is None:
            raise NotFoundError("Image not found or already attached")


def attach_image_to_message(
    image_id: UUID,
    user_id: UUID,
    message_id: UUID,
    connection: Connection,
) -> bytes:
    statement = (
        update(ImageAttachment)
        .where(
            ImageAttachment.id == image_id,
            ImageAttachment.user_id == user_id,
            ImageAttachment.message_id.is_(None),
        )
        .values(message_id=message_id)
        .returning(ImageAttachment.image_bytes)
    )
    image_bytes = connection.execute(statement).scalar_one_or_none()
    if image_bytes is None:
        raise NotFoundError("Image not found or already attached")

    return image_bytes