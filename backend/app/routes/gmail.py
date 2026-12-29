import os
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated, Optional
from urllib.parse import urlencode
from uuid import UUID

import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import transaction_scope
from app.core.responses import success_response
from app.dependencies.auth import verify_token
from app.models.gmail_connection import GmailConnection


router = APIRouter(prefix="/gmail", tags=["Gmail"])
CurrentUserId = Annotated[UUID, Depends(verify_token)]

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
STATE_COOKIE = "gmail_oauth_state"
STATE_TTL = 600
_pending: dict[str, tuple[UUID, float]] = {}
_pending_lock = Lock()


def google_config() -> tuple[str, str, str, Fernet]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "")
    token_key = os.getenv("GMAIL_TOKEN_KEY", "")

    if not all((client_id, client_secret, redirect_uri, token_key)):
        raise HTTPException(503, "Gmail integration is not configured.")

    try:
        cipher = Fernet(token_key.encode("ascii"))
    except (ValueError, UnicodeError) as error:
        raise HTTPException(503, "Gmail token encryption is not configured.") from error

    return client_id, client_secret, redirect_uri, cipher


@router.post("/connect")
def connect_gmail(user_id: CurrentUserId, response: Response):
    client_id, _, redirect_uri, _ = google_config()
    state = token_urlsafe(32)
    now = monotonic()

    with _pending_lock:
        for key, (owner_id, expires_at) in list(_pending.items()):
            if expires_at <= now or owner_id == user_id:
                del _pending[key]
        _pending[state] = (user_id, now + STATE_TTL)

    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=STATE_TTL,
        httponly=True,
        secure=redirect_uri.startswith("https://"),
        samesite="lax",
        path="/gmail/callback",
    )
    response.headers["Cache-Control"] = "no-store"

    query = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_SCOPE,
        "access_type": "offline",
        "prompt": "consent select_account",
        "state": state,
    })
    return success_response(data={
        "authorization_url": f"https://accounts.google.com/o/oauth2/v2/auth?{query}",
    })


@router.get("/callback")
def gmail_callback(
    request: Request,
    response: Response,
    state: Optional[str] = None,
    code: Optional[str] = None,
    error: Optional[str] = None,
):
    cookie_state = request.cookies.get(STATE_COOKIE, "")
    if not state or not state.isascii() or not compare_digest(state, cookie_state):
        raise HTTPException(400, "Invalid Gmail connection state. Start again.")

    with _pending_lock:
        pending = _pending.pop(state, None)

    if pending is None or pending[1] <= monotonic():
        raise HTTPException(400, "The Gmail connection expired. Start again.")

    if error or not code:
        raise HTTPException(400, "Google authorization was not completed.")

    user_id = pending[0]
    client_id, client_secret, redirect_uri, cipher = google_config()

    try:
        with httpx.Client(timeout=15) as client:
            token_response = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_response.raise_for_status()
            tokens = token_response.json()
            access_token = tokens.get("access_token")
            refresh_token = tokens.get("refresh_token")

            if not access_token or not refresh_token:
                raise HTTPException(502, "Google did not grant offline access. Reconnect Gmail.")
            if GMAIL_SCOPE not in tokens.get("scope", "").split():
                raise HTTPException(403, "Gmail read-only permission was not granted.")

            profile_response = client.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            profile_response.raise_for_status()
            email = profile_response.json()["emailAddress"]
    except (httpx.HTTPError, ValueError, KeyError) as problem:
        raise HTTPException(502, "Could not complete the Gmail connection.") from problem

    encrypted_token = cipher.encrypt(refresh_token.encode("utf-8"))
    statement = insert(GmailConnection).values(
        user_id=user_id,
        email=email,
        encrypted_refresh_token=encrypted_token,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[GmailConnection.user_id],
        set_={"email": email, "encrypted_refresh_token": encrypted_token},
    )

    with transaction_scope() as connection:
        connection.execute(statement)

    response.delete_cookie(STATE_COOKIE, path="/gmail/callback")
    response.headers["Cache-Control"] = "no-store"
    return success_response(
        data={"connected": True, "email": email},
        message="Gmail connected. You can close this tab.",
    )


@router.get("/status")
def gmail_status(user_id: CurrentUserId):
    statement = select(GmailConnection.email).where(
        GmailConnection.user_id == user_id,
    )
    with transaction_scope() as connection:
        email = connection.execute(statement).scalar_one_or_none()

    return success_response(data={"connected": email is not None, "email": email})