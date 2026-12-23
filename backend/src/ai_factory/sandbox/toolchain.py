"""The pinned dependencies generated applications are built and tested with.

Installing packages is the only moment untrusted-by-default downloads enter the system, so it is an
explicit command with hashes checked against the lock files. Runs then use the result read-only and
completely offline: an agent cannot add a dependency, and a typo cannot install a hostile package.
"""

import datetime as dt
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from ai_factory.domain.errors import ToolchainMissingError
from ai_factory.generator.scaffold import TEMPLATE_DIR
from ai_factory.security.advisories import AdvisoryReport, Package, check_advisories

PYTHON_LOCK = TEMPLATE_DIR / "backend" / "requirements-dev.txt"
NODE_MANIFEST = TEMPLATE_DIR / "frontend" / "package.json"
NODE_LOCK = TEMPLATE_DIR / "frontend" / "package-lock.json"
SUPPORTED_NODE = "22.22.2, 24.15, 26 or newer"
_OLDEST_PATCH = {22: (22, 22, 2), 24: (24, 15, 0)}

_INSTALL_TIMEOUT = 1800
_REQUIREMENT = re.compile(r"^([A-Za-z0-9._-]+)==([^\s;\\]+)", re.MULTILINE)

Log = Callable[[str], None]


class Manifest(BaseModel):
    """Written last, so its presence means the installation finished."""

    key: str
    built_at: dt.datetime
    python_version: str
    node_version: str
    packages: list[Package]
    advisories: AdvisoryReport


@dataclass(frozen=True)
class Toolchain:
    root: Path
    node: Path
    manifest: Manifest

    @property
    def python(self) -> Path:
        return self.root / "python" / "bin" / "python"

    @property
    def ruff(self) -> Path:
        return self.root / "python" / "bin" / "ruff"

    @property
    def node_modules(self) -> Path:
        return self.root / "node" / "node_modules"

    @property
    def readable(self) -> tuple[Path, ...]:
        return (self.root, *python_files(), *_library_directories(self.node))

    @property
    def executable(self) -> tuple[Path, ...]:
        return (
            *python_programs(),
            self.root / "python" / "bin",
            self.node_modules,
            self.node,
        )


class ToolchainManager:
    def __init__(self, home: Path) -> None:
        self._home = home / "toolchains"

    @property
    def root(self) -> Path:
        return self._home / _lock_key()

    def current(self) -> Toolchain:
        manifest = self.root / "manifest.json"
        if not manifest.exists():
            raise ToolchainMissingError(
                "The dependencies of generated applications are not installed. "
                "Run 'ai-factory setup'."
            )
        return Toolchain(
            root=self.root,
            node=find_node(),
            manifest=Manifest.model_validate_json(manifest.read_text(encoding="utf-8")),
        )

    def build(self, log: Log) -> Toolchain:
        """Install everything. Needs network access; nothing is run besides the installers."""
        node = find_node()
        uv, npm = _require("uv"), _require("npm")
        if self.root.exists():
            shutil.rmtree(self.root)
        node_dir = self.root / "node"
        node_dir.mkdir(parents=True)

        log("Installing Python packages")
        python_dir = self.root / "python"
        _install([uv, "venv", "--quiet", "--python", sys.executable, str(python_dir)], self.root)
        _install(
            [
                uv, "pip", "sync", "--quiet", "--require-hashes", "--only-binary", ":all:",
                "--python", str(python_dir / "bin" / "python"), str(PYTHON_LOCK),
            ],
            self.root,
        )  # fmt: skip

        log("Installing Node packages")
        for source in (NODE_MANIFEST, NODE_LOCK):
            text = source.read_text(encoding="utf-8").replace("__APP_SLUG__", "toolchain")
            (node_dir / source.name).write_text(text, encoding="utf-8")
        # Install scripts of packages are arbitrary code; none of the pinned packages needs them.
        _install([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], node_dir)

        log("Checking known vulnerabilities")
        packages = pinned_packages()
        manifest = Manifest(
            key=self.root.name,
            built_at=dt.datetime.now(dt.UTC),
            python_version=platform.python_version(),
            node_version=_node_version(node),
            packages=packages,
            advisories=check_advisories(packages),
        )
        (self.root / "manifest.json").write_text(
            manifest.model_dump_json(indent=2), encoding="utf-8"
        )
        log("Ready")
        return self.current()


def pinned_packages() -> list[Package]:
    """Name and version of every package in the lock files."""
    python = [
        Package(ecosystem="PyPI", name=name, version=version)
        for name, version in _REQUIREMENT.findall(PYTHON_LOCK.read_text(encoding="utf-8"))
    ]
    lock = json.loads(NODE_LOCK.read_text(encoding="utf-8"))
    node = {
        (path.rpartition("node_modules/")[2], str(entry["version"]))
        for path, entry in lock["packages"].items()
        if path
    }
    return python + [Package(ecosystem="npm", name=n, version=v) for n, v in sorted(node)]


def _lock_key() -> str:
    """Changes whenever the pinned versions or the machine do."""
    digest = hashlib.sha256()
    for path in (PYTHON_LOCK, NODE_LOCK):
        digest.update(path.read_bytes())
    digest.update(f"{platform.python_version()} {platform.system()} {platform.machine()}".encode())
    return digest.hexdigest()[:16]


def python_files() -> tuple[Path, ...]:
    """What the Python that runs the platform needs to read."""
    prefix = Path(sys.base_prefix)
    return (prefix, *_library_directories(prefix.resolve()))


def python_programs() -> tuple[Path, ...]:
    """What has to be executed for that Python to start.

    In the one from python.org or Homebrew the command is a launcher, and the interpreter is an
    application kept elsewhere in the same installation.
    """
    prefix = Path(sys.base_prefix)
    interpreter = prefix / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    return (prefix / "bin", *([interpreter] if interpreter.exists() else []))


def find_node() -> Path:
    path = shutil.which("node")
    if path is None:
        raise ToolchainMissingError("Node.js is not installed")
    node = Path(path).resolve()
    version = _node_version(node)
    if not supports_node(version):
        raise ToolchainMissingError(f"Node.js {version} does not work; {SUPPORTED_NODE} is needed")
    return node


def supports_node(version: str) -> bool:
    """What React Router and jsdom accept: the versions with long-term support, and from 26 on."""
    numbers = tuple(int(part) for part in version.split("-", maxsplit=1)[0].split("."))
    oldest = _OLDEST_PATCH.get(numbers[0])
    return numbers >= oldest if oldest else numbers[0] >= 26


def _node_version(node: Path) -> str:
    result = subprocess.run(
        [str(node), "--version"], capture_output=True, text=True, timeout=20, check=True
    )
    return result.stdout.strip().removeprefix("v")


def _library_directories(program: Path) -> list[Path]:
    """Shared libraries of what is installed with Homebrew live outside its own folder."""
    for prefix in (Path("/opt/homebrew"), Path("/usr/local")):
        if program.is_relative_to(prefix / "Cellar"):
            return [d for d in (prefix / "Cellar", prefix / "opt", prefix / "lib") if d.exists()]
    return []


def _require(program: str) -> str:
    path = shutil.which(program)
    if path is None:
        raise ToolchainMissingError(f"'{program}' is not installed")
    return path


def _install(command: list[str], cwd: Path) -> None:
    result = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, timeout=_INSTALL_TIMEOUT, check=False
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()[-1500:]
        raise ToolchainMissingError(f"'{Path(command[0]).name}' failed: {detail}")
