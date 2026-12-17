"""Runtime settings, read once from the environment."""
import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    db_path: str = os.environ.get("DB_PATH", "/data/pipelyn.db")
    jwt_secret: str = os.environ.get("JWT_SECRET", "dev-only-secret")
    seed_secret: str = os.environ.get("SEED_SECRET", "dev-only-seed")
    public_port: int = int(os.environ.get("PUBLIC_PORT", "8000"))
    internal_port: int = int(os.environ.get("INTERNAL_PORT", "8081"))
    session_hours: int = 8
    env: dict = field(default_factory=lambda: dict(os.environ))


settings = Settings()
