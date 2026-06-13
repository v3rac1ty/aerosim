"""Minimal, dependency-free JWT (HS256) and auth dependencies.

Implemented with the stdlib so the backend has no crypto dependency for the
MVP. Tokens are signed and verified with a constant-time comparison.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings

_bearer = HTTPBearer(auto_error=False)


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_token(subject: str, settings: Settings | None = None,
                 extra: dict | None = None) -> str:
    settings = settings or get_settings()
    if settings.jwt_algorithm != "HS256":
        raise ValueError("Only HS256 is supported")
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + settings.jwt_expire_minutes * 60,
    }
    if extra:
        payload.update(extra)
    segments = [
        _b64u_encode(json.dumps(header, separators=(",", ":")).encode()),
        _b64u_encode(json.dumps(payload, separators=(",", ":")).encode()),
    ]
    signing_input = ".".join(segments).encode("ascii")
    signature = hmac.new(settings.jwt_secret.encode(), signing_input, hashlib.sha256).digest()
    segments.append(_b64u_encode(signature))
    return ".".join(segments)


def decode_token(token: str, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
    except ValueError as exc:
        raise ValueError("Malformed token") from exc

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected = hmac.new(settings.jwt_secret.encode(), signing_input, hashlib.sha256).digest()
    actual = _b64u_decode(sig_b64)
    if not hmac.compare_digest(expected, actual):
        raise ValueError("Invalid signature")

    payload = json.loads(_b64u_decode(payload_b64))
    if "exp" in payload and int(payload["exp"]) < int(time.time()):
        raise ValueError("Token expired")
    return payload


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> str:
    """Return the authenticated user id.

    When AUTH_REQUIRED is false (dev default), unauthenticated requests are
    treated as the 'anonymous' user. When true, a valid Bearer token is
    required.
    """
    if credentials is not None:
        try:
            return str(decode_token(credentials.credentials, settings)["sub"])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
            ) from exc
    if settings.auth_required:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    return "anonymous"


def user_from_token_string(token: str | None, settings: Settings | None = None) -> str:
    """Resolve a user id from a raw token (used for WebSocket query auth)."""
    settings = settings or get_settings()
    if not token:
        if settings.auth_required:
            raise ValueError("Authentication required")
        return "anonymous"
    return str(decode_token(token, settings)["sub"])
