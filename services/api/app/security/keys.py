"""API keys: pk_<8 hex id>_<32 hex secret>. Only a SHA-256 of the key is stored."""
import hashlib
import re
import secrets

_KEY = re.compile(r"^(pk_[0-9a-f]{8})_[0-9a-f]{32}$")


def digest(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode()).hexdigest()


def mint() -> tuple[str, str, str]:
    """Returns (plaintext, prefix, digest)."""
    plaintext = f"pk_{secrets.token_hex(4)}_{secrets.token_hex(16)}"
    return plaintext, plaintext[:11], digest(plaintext)


def parse(plaintext: str) -> tuple[str, str] | None:
    """Returns (prefix, digest) for a well-formed key, else None."""
    match = _KEY.match(plaintext)
    if not match:
        return None
    return match.group(1), digest(plaintext)
