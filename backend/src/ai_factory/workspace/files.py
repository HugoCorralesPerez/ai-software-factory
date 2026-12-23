"""Every read and write of a generated project goes through here.

Rules, in the order they are checked: the path stays inside the project, the author is allowed to
write it, and it is not locked. Prompts ask agents to behave; this module does not need them to.
"""

import difflib
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ai_factory.agents.profiles import PLATFORM, profile_of
from ai_factory.domain.errors import NotFoundError, PermissionDeniedError

MAX_FILE_BYTES = 200_000
MAX_PICTURE_BYTES = 2_000_000
_MAX_DIFF_LINES = 2000

# Links to the toolchain, caches and local data are not part of the project.
IGNORED_DIRECTORIES = frozenset(
    {".cache", ".sandbox", ".venv", "__pycache__", "coverage", "data", "dist", "node_modules"}
)
_LOCAL_FILE = re.compile(r"\.env(?!\.example$).*|.*\.(?:db|sqlite3?)(?:-\w+)?|\.DS_Store")
"""Secrets, databases and droppings of the system: they are never shown, reviewed or delivered."""


@dataclass(frozen=True)
class Change:
    path: str
    action: str
    author: str
    content_hash: str
    diff: str
    lines_added: int
    lines_removed: int


class ProjectFiles:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._locked: dict[str, str] = {}

    # Reading ----------------------------------------------------------------------------------

    def resolve(self, path: str) -> Path:
        """Absolute location of a project path, or an error if it points anywhere else."""
        pure = PurePosixPath(path)
        if not path or pure.is_absolute() or ".." in pure.parts or "\\" in path or "\0" in path:
            raise PermissionDeniedError(f"'{path}' is not a path inside the project")
        target = self.root / pure
        if not target.resolve().is_relative_to(self.root):
            raise PermissionDeniedError(f"'{path}' leads outside the project")
        return target

    def exists(self, path: str) -> bool:
        return self.resolve(path).is_file()

    def read(self, path: str) -> str:
        target = self.resolve(path)
        if not target.is_file():
            raise NotFoundError(f"'{path}' does not exist")
        return target.read_text(encoding="utf-8", errors="replace")

    def paths(self) -> list[str]:
        """Every file of the project, without dependencies, caches, local data or secrets."""
        found: list[str] = []
        for directory, names, files in self.root.walk():
            names[:] = sorted(
                n
                for n in names
                if n not in IGNORED_DIRECTORIES and not (directory / n).is_symlink()
            )
            found.extend(
                (directory / name).relative_to(self.root).as_posix()
                for name in sorted(files)
                if not (directory / name).is_symlink() and not _LOCAL_FILE.fullmatch(name)
            )
        return sorted(found)

    # Writing ----------------------------------------------------------------------------------

    def write(self, path: str, content: str, *, author: str) -> Change | None:
        """Store a file. Returns ``None`` when nothing changed."""
        target = self.resolve(path)
        self._authorise(path, author)
        if len(content.encode()) > MAX_FILE_BYTES:
            raise PermissionDeniedError(f"'{path}' is larger than {MAX_FILE_BYTES} bytes")
        before = self.read(path) if target.is_file() else None
        if before == content:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return _describe(path, before, content, author)

    def add_picture(self, path: str, source: Path, *, author: str) -> Change:
        """Copy a screenshot into the project."""
        target = self.resolve(path)
        self._authorise(path, author)
        if target.suffix != ".png" or source.stat().st_size > MAX_PICTURE_BYTES:
            raise PermissionDeniedError(f"'{path}' is not a picture that can be stored")
        content = source.read_bytes()
        action = "modified" if target.is_file() else "created"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return Change(path, action, author, hashlib.sha256(content).hexdigest(), "", 0, 0)

    def describe(self, path: str, before: str | None, *, author: str) -> Change | None:
        """What changed in a file since ``before``, including what a formatter did."""
        after = self.read(path)
        return None if after == before else _describe(path, before, after, author)

    def restore(self, path: str, content: str | None) -> None:
        """Undo an attempt: put back earlier content, or remove a file that did not exist."""
        target = self.resolve(path)
        if path in self._locked:
            raise PermissionDeniedError(f"'{path}' is locked")
        if content is None:
            target.unlink(missing_ok=True)
        else:
            target.write_text(content, encoding="utf-8")

    def _authorise(self, path: str, author: str) -> None:
        if author != PLATFORM and not profile_of(author).may_write(path):
            raise PermissionDeniedError(f"{profile_of(author).name} may not write '{path}'")
        if path in self._locked:
            raise PermissionDeniedError(f"'{path}' is locked")

    # Locks ------------------------------------------------------------------------------------

    def lock(self, paths: list[str]) -> None:
        """Make files immutable. Used for tests, so that code has to adapt to them."""
        for path in paths:
            self._locked[path] = digest(self.read(path))

    def lock_as(self, known: dict[str, str]) -> None:
        """Lock files whose right digest was recorded earlier, for example before a restart."""
        self._locked.update(known)

    @property
    def locked(self) -> int:
        return len(self._locked)

    def unlock(self, path: str) -> None:
        self._locked.pop(path, None)

    def tampered(self) -> list[str]:
        """Locked files whose content is not the one that was locked."""
        return [
            path
            for path, expected in self._locked.items()
            if not self.exists(path) or digest(self.read(path)) != expected
        ]


def digest(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def _describe(path: str, before: str | None, after: str, author: str) -> Change:
    diff = list(
        difflib.unified_diff(
            (before or "").splitlines(),
            after.splitlines(),
            fromfile=f"a/{path}" if before is not None else "/dev/null",
            tofile=f"b/{path}",
            lineterm="",
        )
    )
    body = diff[2:]
    return Change(
        path=path,
        action="created" if before is None else "modified",
        author=author,
        content_hash=digest(after),
        diff="\n".join(diff[:_MAX_DIFF_LINES]),
        lines_added=sum(line.startswith("+") for line in body),
        lines_removed=sum(line.startswith("-") for line in body),
    )
