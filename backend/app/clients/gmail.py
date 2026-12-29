from uuid import UUID
from fastapi import HTTPException
import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from app.routes.gmail import google_config
from app.core.db import transaction_scope
from app.models.gmail_connection import GmailConnection


GMAIL_API_URL = "https://gmail.googleapis.com/gmail/v1/users/me"


def get_gmail_access_token(client: httpx.Client, user_id: UUID) -> str:
    statement = select(GmailConnection.encrypted_refresh_token).where(
        GmailConnection.user_id == user_id,
    )
    with transaction_scope() as connection:
        encrypted_token = connection.execute(statement).scalar_one_or_none()

    if encrypted_token is None:
        raise ValueError("Connect your Gmail account before searching emails.")

    try:
        client_id, client_secret, _, cipher = google_config()
        refresh_token = cipher.decrypt(encrypted_token).decode("utf-8")
    except (HTTPException, InvalidToken, UnicodeError) as error:
        raise ValueError("Could not read the Gmail connection. Check the backend configuration.") from error

    try:
        response = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        payload = response.json()
        if response.status_code == 400 and payload.get("error") == "invalid_grant":
            raise ValueError("Your Gmail connection has expired. Reconnect Gmail and try again.")
        response.raise_for_status()
    except (httpx.HTTPError, AttributeError) as error:
        raise ValueError("Could not refresh Gmail access. Try again later.") from error
    except httpx.DecodingError as error:
        raise ValueError("Google returned an unreadable token response.") from error

    access_token = payload.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise ValueError("Google did not return a Gmail access token.")
    return access_token