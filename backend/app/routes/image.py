from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import insert, select

from app.core.db import transaction_scope
from app.core.exceptions import NotFoundError
from app.core.responses import success_response
from app.dependencies.auth import verify_token
from app.models.image_attachment import ImageAttachment


router = APIRouter(prefix="/image", tags=["Image"])
CurrentUserId = Annotated[UUID, Depends(verify_token)]

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_SIDE = 2048
SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}


def normalize_image(raw: bytes) -> tuple[bytes, int, int]:
    try:
        with Image.open(BytesIO(raw)) as source:
            if source.format not in SUPPORTED_FORMATS:
                raise HTTPException(415, "Choose a JPEG, PNG, or WebP image.")
            if source.width * source.height > MAX_PIXELS:
                raise HTTPException(413, "Image dimensions are too large.")
            if getattr(source, "is_animated", False):
                raise HTTPException(415, "Choose a still image.")

            oriented = ImageOps.exif_transpose(source)
            oriented.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)

            rgba = oriented.convert("RGBA")
            flattened = Image.new("RGB", rgba.size, "white")
            flattened.paste(rgba, mask=rgba.getchannel("A"))

            output = BytesIO()
            flattened.save(output, format="JPEG", quality=92)
            return output.getvalue(), flattened.width, flattened.height

    except Image.DecompressionBombError as error:
        raise HTTPException(413, "Image dimensions are too large.") from error
    except (UnidentifiedImageError, OSError) as error:
        raise HTTPException(422, "Could not read this image.") from error


@router.post("", status_code=201)
def upload_image(user_id: CurrentUserId, file: Annotated[UploadFile, File()]):
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image must be 10 MB or smaller.")

    image_bytes, width, height = normalize_image(raw)
    filename = Path(file.filename or "image.jpg").name[:255]

    statement = (
        insert(ImageAttachment)
        .values(user_id=user_id, filename=filename, image_bytes=image_bytes)
        .returning(ImageAttachment.id)
    )
    with transaction_scope() as connection:
        image_id = connection.execute(statement).scalar_one()

    return success_response(
        data={
            "id": image_id,
            "filename": filename,
            "width": width,
            "height": height,
        },
        message="Image uploaded successfully",
    )


@router.get("/{image_id}")
def get_image(image_id: UUID, user_id: CurrentUserId):
    statement = select(ImageAttachment.image_bytes).where(
        ImageAttachment.id == image_id,
        ImageAttachment.user_id == user_id,
    )
    with transaction_scope() as connection:
        image_bytes = connection.execute(statement).scalar_one_or_none()

    if image_bytes is None:
        raise NotFoundError("Image not found")

    return Response(
        content=image_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )