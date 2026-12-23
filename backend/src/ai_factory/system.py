"""What this machine offers, and whether the platform has everything it needs."""

import os
import platform as machine
import shutil
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import psutil

from ai_factory.config import Settings
from ai_factory.domain.errors import FactoryError
from ai_factory.llm.base import ProviderStatus
from ai_factory.llm.registry import create_provider
from ai_factory.platform import Platform
from ai_factory.preferences import Preferences, ProviderName, load_preferences
from ai_factory.quality.browser import browser_version
from ai_factory.sandbox import select_sandbox

PROVIDERS: dict[ProviderName, str] = {
    "ollama": "Ollama",
    "openai": "OpenAI-compatible server",
    "anthropic": "Anthropic",
}


@dataclass(frozen=True)
class Component:
    key: str
    name: str
    ready: bool
    detail: str


@dataclass(frozen=True)
class Provider:
    name: ProviderName
    title: str
    external: bool
    status: ProviderStatus


def providers(settings: Settings, preferences: Preferences) -> list[Provider]:
    """Every provider. One outside this machine is not contacted before it is allowed."""
    found = []
    for name, title in PROVIDERS.items():
        provider = create_provider(name, settings)
        if provider.is_external and not preferences.permissions.external_providers:
            status = ProviderStatus(
                available=False, detail="External. It is not used unless you allow it"
            )
        else:
            status = provider.status()
        found.append(Provider(name, title, provider.is_external, status))
    return found


def components(platform: Platform) -> list[Component]:
    """What a run needs, in the order in which it needs it."""
    preferences = load_preferences(platform.database)
    return [_model(platform.settings, preferences), _sandbox(), _toolchain(platform), _browser()]


def _model(settings: Settings, preferences: Preferences) -> Component:
    chosen = preferences.model
    name = f"Language model ({PROVIDERS[chosen.provider]})"
    found = next(p for p in providers(settings, preferences) if p.name == chosen.provider)
    if not found.status.available:
        return Component("model", name, ready=False, detail=found.status.detail)
    if not chosen.model:
        return Component("model", name, ready=False, detail="No model is chosen yet")
    if chosen.model not in {model.name for model in found.status.models}:
        detail = f"'{chosen.model}' is not installed. Try 'ollama pull {chosen.model}'"
        return Component("model", name, ready=False, detail=detail)
    return Component("model", name, ready=True, detail=chosen.model)


def _sandbox() -> Component:
    name = "Isolation of generated code"
    try:
        capabilities = select_sandbox().capabilities
    except FactoryError as error:
        return Component("sandbox", name, ready=False, detail=str(error))
    return Component("sandbox", name, ready=True, detail=capabilities.summary)


def _toolchain(platform: Platform) -> Component:
    name = "Dependencies of generated applications"
    try:
        manifest = platform.toolchains.current().manifest
    except FactoryError as error:
        return Component("toolchain", name, ready=False, detail=str(error))
    built = manifest.built_at.date().isoformat()
    detail = f"{len(manifest.packages)} pinned packages, installed on {built}"
    return Component("toolchain", name, ready=True, detail=detail)


def _browser() -> Component:
    name = "Browser for end-to-end tests"
    try:
        return Component("browser", name, ready=True, detail=f"Chromium {_chromium()}")
    except FactoryError as error:
        return Component("browser", name, ready=False, detail=str(error))


@lru_cache(maxsize=1)
def _chromium() -> str:
    """Starting a browser takes a moment, and its version does not change. Failures are retried."""
    return browser_version()


@dataclass(frozen=True)
class Machine:
    name: str
    operating_system: str
    processors: int
    memory_gb: float
    free_disk_gb: float
    used_mb: float


def describe_machine(home: Path) -> Machine:
    system = machine.system()
    version = machine.mac_ver()[0] if system == "Darwin" else machine.release()
    return Machine(
        name=machine.machine(),
        operating_system=f"{'macOS' if system == 'Darwin' else system} {version}",
        processors=os.cpu_count() or 1,
        memory_gb=round(psutil.virtual_memory().total / 1024**3, 1),
        free_disk_gb=round(shutil.disk_usage(home).free / 1024**3, 1),
        used_mb=round(_size(home) / 1024**2, 1),
    )


def _size(folder: Path) -> int:
    return sum(
        (directory / name).lstat().st_size
        for directory, _, names in folder.walk()
        for name in names
    )
