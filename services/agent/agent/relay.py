"""Talking to the relay: an Ed25519 identity and signed requests.

The request format is fixed by the relay (see the API's app/agent_auth.py):
X-Agent-Id, X-Agent-Timestamp and X-Agent-Signature over
METHOD \\n PATH[?QUERY] \\n TIMESTAMP \\n sha256-hex(body).
"""
import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from agent import __version__


@dataclass
class Identity:
    key: Ed25519PrivateKey

    @classmethod
    def generate(cls) -> "Identity":
        return cls(Ed25519PrivateKey.generate())

    @classmethod
    def from_seed(cls, seed: bytes) -> "Identity":
        return cls(Ed25519PrivateKey.from_private_bytes(seed))

    @property
    def public_raw(self) -> bytes:
        return self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    @property
    def public_b64(self) -> str:
        return base64.b64encode(self.public_raw).decode()

    @property
    def agent_id(self) -> str:
        return "agt_" + hashlib.sha256(self.public_raw).hexdigest()[:12]

    def seed(self) -> bytes:
        return self.key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())

    def sign(self, method: str, path: str, timestamp: str, body: bytes) -> str:
        message = f"{method.upper()}\n{path}\n{timestamp}\n{hashlib.sha256(body).hexdigest()}".encode()
        return base64.b64encode(self.key.sign(message)).decode()


class Relay:
    """Signed requests to the relay. `skew` shifts the timestamp (for testing clocks)."""

    def __init__(self, base_url: str, identity: Identity | None = None, skew: int = 0, timeout: float = 15):
        self.base = base_url.rstrip("/")
        self.identity = identity
        self.skew = skew
        self.http = httpx.Client(timeout=timeout, headers={"User-Agent": f"pipelyn-agent/{__version__}"})

    def request(self, method: str, path: str, payload: dict | None = None) -> httpx.Response:
        body = json.dumps(payload).encode() if payload is not None else b""
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        if self.identity is not None:
            timestamp = str(int(time.time()) + self.skew)
            headers |= {
                "X-Agent-Id": self.identity.agent_id,
                "X-Agent-Timestamp": timestamp,
                "X-Agent-Signature": self.identity.sign(method, path, timestamp, body),
            }
        return self.http.request(method, self.base + path, content=body, headers=headers)


def save_identity(path: Path, identity: Identity, info: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {**info, "agent_id": identity.agent_id, "key": base64.b64encode(identity.seed()).decode()}
    path.write_text(json.dumps(data, indent=2) + "\n")
    os.chmod(path, 0o600)


def load_identity(path: Path) -> tuple[Identity, dict]:
    data = json.loads(path.read_text())
    return Identity.from_seed(base64.b64decode(data["key"])), data
