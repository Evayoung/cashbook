"""Synchronizer-token helpers for cookie-authenticated requests."""

import hmac
import secrets

from fastapi import HTTPException, Request, status

SESSION_KEY = "csrf_token"


def get_csrf_token(request: Request) -> str:
    token = request.session.get(SESSION_KEY)
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        request.session[SESSION_KEY] = token
    return token


def validate_csrf_token(request: Request, supplied: str | None) -> None:
    expected = request.session.get(SESSION_KEY)
    if not isinstance(expected, str) or not isinstance(supplied, str):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Request security check failed. Reload and try again.",
        )
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Request security check failed. Reload and try again.",
        )
