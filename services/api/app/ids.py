"""Identifiers. Seeded objects get ids derived from the instance seed secret, so
they are unpredictable across instances but stable across a lab reset."""
import hashlib
import hmac
import secrets

from app.config import settings


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def seeded_id(prefix: str, name: str) -> str:
    digest = hmac.new(settings.seed_secret.encode(), f"{prefix}:{name}".encode(), hashlib.sha256)
    return f"{prefix}_{digest.hexdigest()[:12]}"
