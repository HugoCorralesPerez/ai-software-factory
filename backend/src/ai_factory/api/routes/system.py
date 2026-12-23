"""The platform itself: its health, its overview and its configuration."""

import os

from fastapi import APIRouter

from ai_factory import __version__, system
from ai_factory.api import queries, schemas
from ai_factory.api.deps import PlatformDep, ReaderDep, ServiceDep
from ai_factory.config import Settings
from ai_factory.domain.errors import SandboxUnavailableError
from ai_factory.preferences import Preferences, load_preferences, save_preferences
from ai_factory.sandbox import select_sandbox

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> schemas.Health:
    return schemas.Health(version=__version__)


@router.get("/dashboard")
def read_dashboard(session: ReaderDep, service: ServiceDep) -> schemas.DashboardOut:
    return queries.dashboard(session, service)


@router.get("/system")
def read_system(platform: PlatformDep) -> schemas.SystemOut:
    machine = system.describe_machine(platform.settings.home)
    return schemas.SystemOut(
        version=__version__,
        machine=machine.name,
        operating_system=machine.operating_system,
        processors=machine.processors,
        memory_gb=machine.memory_gb,
        free_disk_gb=machine.free_disk_gb,
        home=_home(platform.settings),
        used_mb=machine.used_mb,
        components=[
            schemas.ComponentStatus(
                key=item.key, name=item.name, ready=item.ready, detail=item.detail
            )
            for item in system.components(platform)
        ],
        isolation=_isolation(),
    )


@router.get("/providers")
def list_providers(platform: PlatformDep) -> list[schemas.ProviderOut]:
    preferences = load_preferences(platform.database)
    return [
        schemas.ProviderOut(
            name=item.name,
            title=item.title,
            external=item.external,
            available=item.status.available,
            detail=item.status.detail,
            models=[schemas.ModelOut.model_validate(model) for model in item.status.models],
        )
        for item in system.providers(platform.settings, preferences)
    ]


@router.get("/settings")
def read_settings(platform: PlatformDep) -> schemas.SettingsOut:
    return schemas.SettingsOut(
        preferences=load_preferences(platform.database),
        environment=_environment(platform.settings),
    )


@router.put("/settings")
def change_settings(data: Preferences, platform: PlatformDep) -> schemas.SettingsOut:
    """Change the preferences. Runs that already exist keep the ones they started with."""
    save_preferences(platform.database, data)
    return read_settings(platform)


def _isolation() -> schemas.IsolationOut | None:
    try:
        return schemas.IsolationOut.model_validate(select_sandbox().capabilities)
    except SandboxUnavailableError:
        return None


def _home(settings: Settings) -> str:
    """The data directory, without the name of the user."""
    home = os.path.expanduser("~")  # noqa: PTH111 - a prefix to compare, not a path to open
    return str(settings.home).replace(home, "~", 1)


def _environment(settings: Settings) -> list[schemas.EnvironmentVariable]:
    """What can only be changed outside, where credentials belong. Secrets are never shown."""
    shown = {
        "FACTORY_HOME": (
            "Folder of the database, the projects and the deliveries",
            _home(settings),
        ),
        "FACTORY_PORT": ("Port of this server", str(settings.port)),
        "FACTORY_CONCURRENT_RUNS": ("Runs at the same time", str(settings.concurrent_runs)),
        "FACTORY_LOG_LEVEL": ("Detail of the server log", settings.log_level),
        "FACTORY_OLLAMA_URL": ("Address of Ollama", settings.ollama_url),
        "FACTORY_OPENAI_BASE_URL": (
            "Address of an OpenAI-compatible server",
            settings.openai_base_url,
        ),
    }
    secrets = {
        "FACTORY_OPENAI_API_KEY": (
            "Key of the OpenAI-compatible server",
            bool(settings.openai_api_key.get_secret_value()),
        ),
        "ANTHROPIC_API_KEY": ("Key of Anthropic", bool(os.environ.get("ANTHROPIC_API_KEY"))),
    }
    return [
        schemas.EnvironmentVariable(
            name=name, description=text, value=value, secret=False, is_set=bool(value)
        )
        for name, (text, value) in shown.items()
    ] + [
        schemas.EnvironmentVariable(
            name=name, description=text, value=None, secret=True, is_set=is_set
        )
        for name, (text, is_set) in secrets.items()
    ]
