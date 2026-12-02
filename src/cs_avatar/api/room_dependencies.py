import hmac
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.api.dependencies import get_settings
from cs_avatar.auth.security import digest_secret
from cs_avatar.config import Settings
from cs_avatar.persistence.database import get_db_session
from cs_avatar.persistence.models import AuthSession


async def get_room_session(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthSession:
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 128:
        raise HTTPException(status_code=401, detail="Not authenticated")

    record = await session.scalar(
        select(AuthSession).where(
            AuthSession.id_digest == digest_secret(settings.session_secret, token),
            AuthSession.expires_at > datetime.now(UTC),
            AuthSession.revoked_at.is_(None),
        )
    )
    if record is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return record


def require_same_origin(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    origin = request.headers.get("origin")
    configured_origin = settings.public_app_origin.rstrip("/")
    if origin is None or not hmac.compare_digest(origin, configured_origin):
        raise HTTPException(status_code=403, detail="Origin is not allowed")
