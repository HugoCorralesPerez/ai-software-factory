"""Static configuration: read once from the environment and an optional ``.env`` file.

Anything a user changes while the platform runs (model, limits, permissions) lives in the database
instead; see :mod:`ai_factory.preferences`. Credentials only ever live here.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_HOST = "127.0.0.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="FACTORY_", extra="ignore")

    home: Path = Path.home() / ".ai-software-factory"
    """Database, workspaces, toolchain and deliveries. Kept outside the repository on purpose."""
    port: int = Field(default=8400, ge=1024, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    concurrent_runs: int = Field(default=1, ge=1, le=4)
    """A local model and a browser already use most of a laptop, so runs wait for their turn."""
    allowed_origins: list[str] = ["http://localhost:5180", "http://127.0.0.1:5180"]
    """Extra browser origins, needed only by the development server of the frontend."""

    ollama_url: str = "http://127.0.0.1:11434"
    openai_base_url: str = ""
    openai_api_key: SecretStr = SecretStr("")

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.home / 'factory.db'}"

    @property
    def workspaces_dir(self) -> Path:
        return self.home / "workspaces"

    @property
    def deliveries_dir(self) -> Path:
        return self.home / "deliveries"

    def prepare(self) -> None:
        """Create the data directories, readable only by their owner."""
        for directory in (self.home, self.workspaces_dir, self.deliveries_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self.home.chmod(0o700)
