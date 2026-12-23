"""The package of an application: what travels, that it works, and trying it."""

import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest

from ai_factory.config import Settings
from ai_factory.delivery.packager import Package, build_package, verify_package
from ai_factory.delivery.preview import PreviewManager
from ai_factory.domain.errors import NotFoundError
from ai_factory.persistence.models import Application
from ai_factory.quality.results import SuiteStatus
from ai_factory.quality.suites import run_build
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library

BLUEPRINT = library.load_blueprint()


@pytest.fixture
def pack(reference_tools: ProjectTools, settings: Settings) -> Callable[[], Package]:
    def pack() -> Package:
        target = settings.deliveries_dir / "library-desk-1.0.0.zip"
        return build_package(ProjectFiles(reference_tools.root), BLUEPRINT.slug, target)

    return pack


def test_a_package_that_works_and_can_be_tried(
    reference_tools: ProjectTools,
    pack: Callable[[], Package],
    settings: Settings,
    sandbox: Sandbox,
    toolchain: Toolchain,
) -> None:
    (reference_tools.root / "backend" / ".env").write_text("SECRET=1")
    assert run_build(reference_tools).status is SuiteStatus.PASSED
    package = pack()
    with zipfile.ZipFile(package.path) as archive:
        names = [Path(name) for name in archive.namelist()]
    assert {name.parts[0] for name in names} == {BLUEPRINT.slug}
    assert Path(BLUEPRINT.slug, "frontend/dist/index.html") in names
    hidden = {".env", ".sandbox", "node_modules", "__pycache__", "data"}
    assert not [name for name in names if hidden & set(name.parts)]
    assert pack().sha256 == package.sha256

    gate = verify_package(reference_tools, package, BLUEPRINT)
    assert gate.passed, gate.detail

    delivered = Application(
        id="app_1", slug=BLUEPRINT.slug, archive=package.path.name, sha256=package.sha256
    )
    previews = PreviewManager(settings)
    preview = previews.start(delivered, sandbox, toolchain)
    assert previews.start(delivered, sandbox, toolchain) == preview
    author = {"name": "Ada", "country": None}
    assert httpx2.post(f"{preview.url}/api/authors", json=author).status_code == 201
    previews.stop("app_1")
    assert previews.url("app_1") is None

    again = previews.start(delivered, sandbox, toolchain)
    assert [a["name"] for a in httpx2.get(f"{again.url}/api/authors").json()] == ["Ada"]
    previews.forget("app_1")
    assert not (settings.home / "previews" / "app_1").exists()
    package.path.unlink()
    with pytest.raises(NotFoundError, match="no longer on the disk"):
        previews.start(delivered, sandbox, toolchain)


def test_a_package_that_does_not_start_is_not_verified(
    reference_tools: ProjectTools, pack: Callable[[], Package]
) -> None:
    main = reference_tools.root / "backend" / "app" / "main.py"
    main.write_text("raise RuntimeError('Broken')\n")
    gate = verify_package(reference_tools, pack(), BLUEPRINT)
    assert not gate.passed
    assert "Broken" in gate.detail
