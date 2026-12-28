from typing import Annotated
from uuid import UUID
from fastapi import UploadFile, File, HTTPException
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired
from tempfile import TemporaryDirectory

from pypdf.errors import PdfReadError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import transaction_scope
from app.core.exceptions import ConflictError, NotFoundError
from app.models.pdf_attachment import PdfAttachment
from app.repository.conversation import get_by_id
from app.services.pdf_extraction import extract_pdf_pages
from fastapi import APIRouter, Depends, Query
from urllib.parse import quote
from fastapi import Response
from app.models.conversation import ConversationTable

from app.core.responses import ApiResponse, success_response
from app.dependencies.auth import verify_token
from app.schemas.conversation import (
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdate,
)
from app.services.conversation import (
    delete_conversation,
    list_conversations,
    update_conversation_title,
)
import httpx

from app.models.pdf_passage import PdfPassage
from app.services.pdf_indexing import build_pdf_passages


CurrentUserId = Annotated[UUID, Depends(verify_token)]

router = APIRouter(
    prefix="/conversation",
    tags=["Conversation"],
    dependencies=[Depends(verify_token)],
)


@router.get("", response_model=ApiResponse[ConversationListResponse])
def get_conversations(
    user_id: CurrentUserId,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    return success_response(
        data=list_conversations(user_id, page, limit),
        message="Conversations fetched successfully",
    )


@router.patch(
    "/{conversation_id}",
    response_model=ApiResponse[ConversationResponse],
)
def update_conversation(
    conversation_id: UUID,
    data: ConversationUpdate,
    user_id: CurrentUserId,
):
    return success_response(
        data=update_conversation_title(
            conversation_id,
            user_id,
            data.title,
        ),
        message="Conversation title updated successfully",
    )


@router.delete(
    "/{conversation_id}",
    response_model=ApiResponse[None],
)
def remove_conversation(
    conversation_id: UUID,
    user_id: CurrentUserId,
):
    delete_conversation(conversation_id, user_id)

    return success_response(
        message="Conversation deleted successfully",
    )


MAX_PDF_BYTES = 10 * 1024 * 1024


def require_owned_conversation(conversation_id: UUID, user_id: UUID) -> None:
    if get_by_id(conversation_id, user_id=user_id) is None:
        raise NotFoundError("Conversation not found")


@router.post("/{conversation_id}/pdf", status_code=201)
def upload_pdf(
    conversation_id: UUID,
    user_id: CurrentUserId,
    file: Annotated[UploadFile, File()],
):
    require_owned_conversation(conversation_id, user_id)

    pdf_bytes = file.file.read(MAX_PDF_BYTES + 1)
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF must be 10 MB or smaller.")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(415, "Upload a valid PDF file.")

    filename = Path(file.filename or "document.pdf").name[:255]

    try:
        with TemporaryDirectory(prefix="zero-sugar-upload-") as directory:
            pdf_path = Path(directory) / "upload.pdf"
            pdf_path.write_bytes(pdf_bytes)
            pages = extract_pdf_pages(pdf_path)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except PdfReadError as error:
        raise HTTPException(422, "Could not read this PDF.") from error
    except (CalledProcessError, TimeoutExpired) as error:
        raise HTTPException(422, "Could not extract text from this PDF.") from error
    except FileNotFoundError as error:
        raise HTTPException(503, "PDF OCR is unavailable on the server.") from error

    if not any(page["text"] for page in pages):
        raise HTTPException(422, "No readable text was found in this PDF.")

    try:
        passage_rows = build_pdf_passages(conversation_id, filename, pages)
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            503, "Could not index this PDF. Check that Ollama is running and retry."
        ) from error

    statement = (
        insert(PdfAttachment)
        .values(
            conversation_id=conversation_id,
            filename=filename,
            pdf_bytes=pdf_bytes,
            pages=pages,
        )
        .on_conflict_do_nothing(index_elements=[PdfAttachment.conversation_id])
        .returning(PdfAttachment.conversation_id)
    )
    # with transaction_scope() as connection:
    #     saved_id = connection.execute(statement).scalar_one_or_none()

    with transaction_scope() as connection:
        saved_id = connection.execute(statement).scalar_one_or_none()
        if saved_id is None:
            raise ConflictError("This conversation already has a PDF.")

        connection.execute(insert(PdfPassage), passage_rows)

    if saved_id is None:
        raise ConflictError("This conversation already has a PDF.")

    return success_response(
        data={
            "conversation_id": conversation_id,
            "filename": filename,
            "page_count": len(pages),
        },
        message="PDF attached successfully",
    )



@router.get("/{conversation_id}/pdf")
def get_pdf_metadata(conversation_id: UUID, user_id: CurrentUserId):
    if get_by_id(conversation_id, user_id=user_id) is None:
        raise NotFoundError("Conversation not found")

    statement = select(
        PdfAttachment.filename,
        func.jsonb_array_length(PdfAttachment.pages).label("page_count"),
    ).where(PdfAttachment.conversation_id == conversation_id)
    with transaction_scope() as connection:
        attachment = connection.execute(statement).mappings().one_or_none()

    return success_response(
        data={"conversation_id": conversation_id, **attachment} if attachment else None,
        message="PDF attachment checked",
    )


@router.get("/{conversation_id}/pdf/content")
def get_pdf_content(conversation_id: UUID, user_id: CurrentUserId):
    statement = (
        select(PdfAttachment.filename, PdfAttachment.pdf_bytes)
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
        attachment = connection.execute(statement).mappings().one_or_none()

    if attachment is None:
        raise NotFoundError("PDF not found")

    filename = quote(attachment["filename"], safe="")
    return Response(
        content=attachment["pdf_bytes"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )