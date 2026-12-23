"""Runtime configuration, read once from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_name: str
    database_url: str
    static_dir: Path


def load_settings() -> Settings:
    default_database = f"sqlite:///{BACKEND_DIR / 'data' / 'app.db'}"
    default_static = BACKEND_DIR.parent / "frontend" / "dist"
    return Settings(
        app_name="__APP_NAME__",
        database_url=os.environ.get("DATABASE_URL", default_database),
        static_dir=Path(os.environ.get("STATIC_DIR", default_static)),
    )


settings = load_settings()
