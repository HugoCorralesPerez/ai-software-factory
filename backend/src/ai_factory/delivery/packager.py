"""Build the archive of an application and prove that it works far from here."""

import hashlib
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx2

from ai_factory.delivery.gates import Gate
from ai_factory.domain.blueprint import Blueprint
from ai_factory.quality.running import DidNotStartError, application, create_samples
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools

_EPOCH = (2026, 1, 1, 0, 0, 0)
"""Fixed dates make the same content produce the same archive."""


@dataclass(frozen=True)
class Package:
    path: Path
    sha256: str
    size_bytes: int
    files: int


def build_package(files: ProjectFiles, slug: str, target: Path) -> Package:
    """Zip the sources, the documents and the compiled interface. Nothing else travels."""
    sources = [files.root / path for path in files.paths()]
    compiled = files.root / "frontend" / "dist"
    if compiled.is_dir():
        sources += [p for p in sorted(compiled.rglob("*")) if p.is_file() and not p.is_symlink()]
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_suffix(".partial")
    with zipfile.ZipFile(unfinished, "w", zipfile.ZIP_DEFLATED) as archive:
        for source in sources:
            name = f"{slug}/{source.relative_to(files.root).as_posix()}"
            info = zipfile.ZipInfo(name, date_time=_EPOCH)
            info.external_attr = 0o644 << 16
            archive.writestr(info, source.read_bytes(), zipfile.ZIP_DEFLATED)
    unfinished.replace(target)
    content = target.read_bytes()
    return Package(target, hashlib.sha256(content).hexdigest(), len(content), len(sources))


def verify_package(tools: ProjectTools, package: Package, blueprint: Blueprint) -> Gate:
    """Unpack in an empty folder, start the application from there and use it."""
    title = "The package works on its own"
    folder = Path(tempfile.mkdtemp(prefix="package-", dir=tools.root.parent))
    try:
        with zipfile.ZipFile(package.path) as archive:
            archive.extractall(folder)
        elsewhere = tools.at(folder / blueprint.slug)
        with application(elsewhere, "package") as app:
            app.start()
            index = app.client.get("/")
            if index.status_code != 200 or 'id="root"' not in index.text:
                raise AssertionError(f"GET / answered {index.status_code} without the interface")
            create_samples(blueprint, app.client)
    except (AssertionError, DidNotStartError, httpx2.HTTPError, zipfile.BadZipFile) as error:
        return Gate(key="package", title=title, passed=False, detail=str(error))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    detail = (
        f"{package.files} files, {package.size_bytes / 1024:.0f} KB. Unpacked in an empty folder, "
        "it started, served its interface and stored data"
    )
    return Gate(key="package", title=title, passed=True, detail=detail)
