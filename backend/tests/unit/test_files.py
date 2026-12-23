from pathlib import Path

import pytest

from ai_factory.agents.profiles import PLATFORM, PROFILES, AgentRole
from ai_factory.domain.errors import NotFoundError, PermissionDeniedError
from ai_factory.workspace.files import MAX_FILE_BYTES, ProjectFiles

BACKEND = AgentRole.BACKEND_DEVELOPER
SERVICE = "backend/app/services/books.py"


@pytest.fixture
def files(tmp_path: Path) -> ProjectFiles:
    root = tmp_path / "project"
    root.mkdir()
    return ProjectFiles(root)


def test_changes_are_described_with_a_diff(files: ProjectFiles) -> None:
    created = files.write(SERVICE, "one\ntwo\n", author=BACKEND)
    changed = files.write(SERVICE, "one\nthree\nfour\n", author=BACKEND)
    assert created
    assert changed
    assert (created.action, created.lines_added, created.lines_removed) == ("created", 2, 0)
    assert (changed.action, changed.lines_added, changed.lines_removed) == ("modified", 2, 1)
    assert "-two" in changed.diff
    assert "+three" in changed.diff
    assert files.write(SERVICE, "one\nthree\nfour\n", author=BACKEND) is None


@pytest.mark.parametrize(
    "path",
    ["../outside.py", "/etc/passwd", "backend/../../outside.py", "", "a\\b", "backend/\0x"],
)
def test_paths_outside_the_project_are_refused(files: ProjectFiles, path: str) -> None:
    with pytest.raises(PermissionDeniedError):
        files.write(path, "x", author=PLATFORM)
    with pytest.raises(PermissionDeniedError):
        files.read(path)


def test_links_cannot_be_used_to_escape(files: ProjectFiles, tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("secret")
    (files.root / "backend").mkdir()
    (files.root / "backend" / "link.txt").symlink_to(secret)
    (files.root / "backend" / "folder").symlink_to(tmp_path)
    for path in ("backend/link.txt", "backend/folder/secret.txt"):
        with pytest.raises(PermissionDeniedError):
            files.read(path)
        with pytest.raises(PermissionDeniedError):
            files.write(path, "x", author=PLATFORM)
    assert files.paths() == []
    assert secret.read_text() == "secret"


@pytest.mark.parametrize(
    ("role", "path"),
    [
        (BACKEND, "backend/tests/api/test_books.py"),
        (BACKEND, "backend/tests/acceptance/test_books.py"),
        (BACKEND, "backend/app/core/database.py"),
        (BACKEND, "backend/app/routers/books.py"),
        (BACKEND, "frontend/src/pages/BooksPage.tsx"),
        (BACKEND, "backend/requirements.txt"),
        (AgentRole.FRONTEND_DEVELOPER, "frontend/src/pages/BooksPage.test.tsx"),
        (AgentRole.FRONTEND_DEVELOPER, "frontend/package.json"),
        (AgentRole.FRONTEND_DEVELOPER, SERVICE),
        (AgentRole.QA_ENGINEER, SERVICE),
        (AgentRole.DOCUMENTATION_ENGINEER, "docs/../Makefile"),
        (AgentRole.CODE_REVIEWER, SERVICE),
        (AgentRole.RELEASE_MANAGER, "README.md"),
    ],
)
def test_agents_only_write_in_their_area(files: ProjectFiles, role: AgentRole, path: str) -> None:
    with pytest.raises(PermissionDeniedError):
        files.write(path, "x", author=role)
    assert files.paths() == []


def test_no_developer_can_write_a_test() -> None:
    tests = [
        "backend/tests/unit/test_x.py",
        "backend/tests/conftest.py",
        "frontend/src/App.test.tsx",
    ]
    for role in (AgentRole.BACKEND_DEVELOPER, AgentRole.FRONTEND_DEVELOPER):
        assert not any(PROFILES[role].may_write(path) for path in tests)


def test_locked_files_cannot_change_and_tampering_is_noticed(files: ProjectFiles) -> None:
    path = "backend/tests/api/test_books.py"
    files.write(path, "original", author=PLATFORM)
    files.lock([path])
    with pytest.raises(PermissionDeniedError):
        files.write(path, "weaker", author=PLATFORM)
    assert files.tampered() == []
    (files.root / path).write_text("changed behind the platform's back")
    assert files.tampered() == [path]


def test_dependencies_data_and_secrets_are_not_project_files(files: ProjectFiles) -> None:
    kept = [".env.example", "backend/app/main.py"]
    local = [
        ".DS_Store",
        ".env",
        ".env.local",
        "backend/app.db",
        "backend/app.sqlite3",
        "backend/app.db-journal",
        "backend/data/app.db",
        "frontend/node_modules/react/index.js",
    ]
    for path in kept + local:
        target = files.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x")
    assert files.paths() == kept


def test_missing_and_oversized_files(files: ProjectFiles) -> None:
    with pytest.raises(NotFoundError):
        files.read("backend/app/none.py")
    with pytest.raises(PermissionDeniedError):
        files.write(SERVICE, "x" * (MAX_FILE_BYTES + 1), author=BACKEND)
