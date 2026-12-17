"""Session tokens (JWT, HS256)."""
from datetime import timedelta

import jwt

from app.clock import now
from app.config import settings


def issue(user_id: str, tenant_id: str) -> str:
    issued = now()
    claims = {"sub": user_id, "tid": tenant_id, "iat": issued, "exp": issued + timedelta(hours=settings.session_hours)}
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def decode(token: str) -> dict:
    """Raises jwt.InvalidTokenError when the token is invalid or expired."""
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], options={"require": ["sub", "tid", "exp"]})
