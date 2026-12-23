"""What the user can change while the platform runs: model, limits and permissions."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Preference

ProviderName = Literal["ollama", "openai", "anthropic"]
_KEY = "preferences"


class ModelPreferences(BaseModel):
    provider: ProviderName = "ollama"
    model: str = Field(default="", max_length=120)
    """Empty until a model is chosen; the platform then suggests an installed one."""
    temperature: float = Field(default=0.2, ge=0, le=1.5)
    context_window: int = Field(default=16_384, ge=8_192, le=262_144)
    reasoning: bool = False


class Limits(BaseModel):
    """Budgets of a run. Whatever happens, a run ends."""

    run_minutes: int = Field(default=240, ge=10, le=1440)
    model_calls: int = Field(default=300, ge=20, le=5000)
    tokens: int = Field(default=2_000_000, ge=50_000, le=100_000_000)
    attempts_per_answer: int = Field(default=4, ge=1, le=10)
    """Times a model may correct an answer rejected by a check."""
    attempts_per_task: int = Field(default=2, ge=1, le=5)
    fix_iterations: int = Field(default=5, ge=0, le=20)
    attempts_per_failure: int = Field(default=3, ge=1, le=10)
    parallel_tasks: int = Field(default=1, ge=1, le=8)
    sandbox_seconds: int = Field(default=180, ge=10, le=1800)
    sandbox_memory_mb: int = Field(default=2048, ge=512, le=16_384)

    def times(self, grants: int) -> "Limits":
        """The budget of a run that was granted several times. Limits per action do not grow."""
        budget = (
            "run_minutes",
            "model_calls",
            "tokens",
            "fix_iterations",
            "attempts_per_failure",
        )
        return self.model_copy(update={name: getattr(self, name) * grants for name in budget})


class Permissions(BaseModel):
    external_providers: bool = False
    """Send specifications and generated code to a model outside this machine."""
    resume_on_start: bool = True
    """Continue the runs that were in progress when the platform was closed."""


class Preferences(BaseModel):
    model: ModelPreferences = ModelPreferences()
    limits: Limits = Limits()
    permissions: Permissions = Permissions()


class RunOptions(BaseModel):
    """Snapshot taken when a run is created, so that later changes do not rewrite its rules."""

    limits: Limits = Limits()
    temperature: float = 0.2
    context_window: int = 16_384
    reasoning: bool = False
    review_requirements: bool = False
    review_architecture: bool = False


def load_preferences(database: Database) -> Preferences:
    with database.read() as session:
        row = session.get(Preference, _KEY)
        return Preferences.model_validate(row.value) if row else Preferences()


def save_preferences(database: Database, preferences: Preferences) -> None:
    value: dict[str, Any] = preferences.model_dump(mode="json")
    with database.write() as session:
        session.merge(Preference(key=_KEY, value=value))
