"""The HTTP interface: what it answers, what it refuses and what it never shows."""

import itertools
import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from ai_factory import system
from ai_factory.api.app import create_app
from ai_factory.config import Settings
from ai_factory.domain.errors import ConflictError
from ai_factory.domain.states import RunActivity, RunState
from ai_factory.llm.base import ModelInfo, ProviderStatus
from ai_factory.orchestrator import engine
from ai_factory.orchestrator.context import Step
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.orchestrator.service import RunService
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import FileChange, TestCase, TestRun
from ai_factory.platform import Platform
from ai_factory.preferences import ModelPreferences, Preferences, save_preferences
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from tests.support.fakes import ScriptedProvider
from tests.support.librarian import Librarian
from tests.support.records import add_run, task
from tests.support.requirements import SPECIFICATION

API = "/api/v1"
PROJECT = {"name": "Library Desk", "specification": SPECIFICATION}


@pytest.fixture
def model() -> Librarian:
    return Librarian()


@pytest.fixture
def platform(settings: Settings, model: Librarian) -> Platform:
    """The platform with a scripted model, and without tools: no test here develops anything."""
    settings.openai_api_key = settings.openai_api_key.__class__("sk-very-secret")
    database = Database(settings.database_url)
    database.migrate()
    save_preferences(database, Preferences(model=ModelPreferences(model="scripted-model")))
    provider = ScriptedProvider(model)
    service = RunService(
        database,
        settings,
        provider=lambda _name, _settings: provider,
        sandbox=lambda: create_autospec(Sandbox, instance=True),
        toolchain=lambda: create_autospec(Toolchain, instance=True),
    )
    return Platform(settings, service=service)


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>Factory</title>")
    (folder / "assets" / "app.js").write_text("console.log(1)")
    return folder


@pytest.fixture
def client(platform: Platform, frontend: Path) -> Iterator[TestClient]:
    app = create_app(platform, frontend=frontend)
    with TestClient(app, base_url="http://127.0.0.1:8400") as client:
        yield client


@pytest.fixture
def ends_at_planning(monkeypatch: pytest.MonkeyPatch) -> None:
    ending = Step(RunState.FAILED, "End of the test", error="End of the test")
    monkeypatch.setitem(engine.PHASES, RunState.DEVELOPING, lambda _: ending)


def finished(client: TestClient, run_id: str) -> dict[str, object]:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        run: dict[str, object] = client.get(f"{API}/runs/{run_id}").json()
        if run["activity"] not in {"queued", "running"}:
            return run
        time.sleep(0.02)
    raise AssertionError("The run did not stop")


# Runs ---------------------------------------------------------------------------------------------


@pytest.mark.usefixtures("ends_at_planning")
def test_a_project_becomes_a_run_that_can_be_followed(client: TestClient) -> None:
    project = client.post(f"{API}/projects", json=PROJECT).json()
    started = client.post(f"{API}/projects/{project['id']}/runs", json={})
    assert started.status_code == 201
    run_id = started.json()["id"]
    run = finished(client, run_id)
    assert (run["state"], run["error"]) == ("failed", "End of the test")
    assert run["specification"] == SPECIFICATION.strip()
    assert run["usage"]["model_calls"] == 6
    assert [phase["state"] for phase in run["phases"]][:3] == [
        "created",
        "analyzing",
        "requirements_ready",
    ]
    clock = [(phase["worked_from"], phase["worked_to"]) for phase in run["phases"]]
    assert all(left == entered for (_, left), (entered, _) in itertools.pairwise(clock))
    assert clock[0][0] == 0 < clock[-1][1] <= run["active_seconds"]

    tasks = client.get(f"{API}/runs/{run_id}/tasks").json()
    assert next(t for t in tasks if t["key"] == "BE-3")["depends_on"] == ["BE-1", "BE-2"]
    documents = client.get(f"{API}/runs/{run_id}/artifacts").json()
    assert [d["kind"] for d in documents] == ["requirements", "architecture", "plan"]
    document = client.get(f"{API}/runs/{run_id}/artifacts/requirements").json()
    assert document["versions"] == [1]
    assert "AC-1.1" in document["markdown"]
    calls = client.get(f"{API}/runs/{run_id}/model-calls").json()
    call = client.get(f"{API}/model-calls/{calls[0]['id']}").json()
    assert "Register books and their authors" in call["messages"][0]["content"]
    assert client.get(f"{API}/dashboard").json()["totals"]["failed_runs"] == 1


def test_the_dashboard_lists_the_agents_that_work_and_not_the_platform(
    client: TestClient, platform: Platform
) -> None:
    journal = add_run(platform.database, activity=RunActivity.RUNNING)
    with platform.database.write() as session:
        for number, agent in enumerate(("platform", "backend_developer"), start=1):
            doing = task(f"T-{number}", number)
            doing.run_id, doing.agent, doing.status = journal.run_id, agent, "running"
            session.add(doing)

    assert client.get(f"{API}/dashboard").json()["working_agents"] == ["backend_developer"]


def test_every_page_shows_the_time_worked_until_now(
    client: TestClient, platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    ended = add_run(platform.database, activity=RunActivity.FINISHED)
    ended.set_active_time(30)
    working = add_run(platform.database, activity=RunActivity.RUNNING)
    working.set_active_time(5)
    clocks = {working.run_id: 65.0}
    monkeypatch.setattr(platform.service, "active_seconds", clocks.get)

    dashboard = client.get(f"{API}/dashboard").json()
    assert dashboard["totals"]["active_seconds"] == 95
    assert [run["active_seconds"] for run in dashboard["active"]] == [65]
    assert [run["active_seconds"] for run in client.get(f"{API}/runs").json()] == [65, 30]
    for path in ("", "/live"):
        run = client.get(f"{API}/runs/{working.run_id}{path}").json()
        assert run["active_seconds"] == 65


@pytest.mark.usefixtures("ends_at_planning")
def test_the_log_is_streamed_from_where_the_browser_left_it(client: TestClient) -> None:
    project = client.post(f"{API}/projects", json=PROJECT).json()
    run_id = client.post(f"{API}/projects/{project['id']}/runs", json={}).json()["id"]
    finished(client, run_id)
    events = client.get(f"{API}/runs/{run_id}/events").json()
    seen = events[-3]["seq"]

    closing = client.app.state.closing  # type: ignore[attr-defined]
    timer = threading.Timer(0.3, lambda: client.portal.call(closing.set))  # type: ignore[union-attr]
    timer.start()
    with client.stream(
        "GET", f"{API}/runs/{run_id}/stream", headers={"Last-Event-ID": str(seen)}
    ) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = list(response.iter_lines())
    received = [json.loads(ln.removeprefix("data: ")) for ln in lines if ln.startswith("data: {")]
    closing.clear()
    assert [item["seq"] for item in received if "seq" in item] == [e["seq"] for e in events[-2:]]
    live = next(item for item in received if "seq" not in item)
    assert (live["state"], live["progress"]) == ("failed", None)


def test_a_review_through_the_api(client: TestClient) -> None:
    project = client.post(f"{API}/projects", json=PROJECT).json()
    run_id = client.post(
        f"{API}/projects/{project['id']}/runs", json={"review_requirements": True}
    ).json()["id"]
    assert finished(client, run_id)["pending_approval"] == "requirements"
    rejected = {"approved": False, "comment": "Add loans"}
    assert client.post(f"{API}/runs/{run_id}/decision", json=rejected).status_code == 202
    assert finished(client, run_id)["pending_approval"] == "requirements"
    assert client.get(f"{API}/runs/{run_id}/artifacts/requirements").json()["versions"] == [1, 2]
    assert client.post(f"{API}/runs/{run_id}/cancel").status_code == 202
    assert client.post(f"{API}/runs/{run_id}/cancel").status_code == 409


def test_a_project_is_deleted_with_everything_it_left(
    client: TestClient, platform: Platform
) -> None:
    project = client.post(f"{API}/projects", json=PROJECT).json()
    run_id = client.post(
        f"{API}/projects/{project['id']}/runs", json={"review_requirements": True}
    ).json()["id"]
    finished(client, run_id)
    folder = platform.settings.workspaces_dir / run_id
    assert folder.is_dir()
    assert client.delete(f"{API}/projects/{project['id']}").status_code == 409
    client.post(f"{API}/runs/{run_id}/cancel")
    assert client.delete(f"{API}/projects/{project['id']}").status_code == 204
    assert not folder.exists()
    assert client.get(f"{API}/runs/{run_id}").status_code == 404
    assert client.get(f"{API}/projects").json() == []


# Evidence -----------------------------------------------------------------------------------------


def test_files_of_a_run_and_nothing_else(client: TestClient, platform: Platform) -> None:
    journal = add_run(platform.database)
    root = platform.settings.workspaces_dir / journal.run_id / "project"
    (root / "backend").mkdir(parents=True)
    (root / "backend" / "main.py").write_text("print('hello')\n")
    (root.parent / "secret.txt").write_text("do not show")
    (root / "link.txt").symlink_to(root.parent / "secret.txt")
    with platform.database.write() as session:
        session.add(
            FileChange(
                run_id=journal.run_id, path="backend/main.py", action="created", origin="template",
                agent="platform", content_hash="0" * 64,
            )
        )  # fmt: skip
    files = client.get(f"{API}/runs/{journal.run_id}/files").json()
    assert files == [
        {"path": "backend/main.py", "size": 15, "origin": "template", "protected": True}
    ]
    url = f"{API}/runs/{journal.run_id}/files/content"
    assert client.get(url, params={"path": "backend/main.py"}).json()["content"].startswith("print")
    for path in ("../secret.txt", "link.txt", "/etc/passwd", "backend"):
        assert client.get(url, params={"path": path}).status_code == 404


def test_the_results_of_the_tests(client: TestClient, platform: Platform) -> None:
    journal = add_run(platform.database)
    suite = {
        "name": "backend", "title": "Backend", "status": "failed", "reason": "", "passed": 1,
        "failed": 1, "skipped": 0, "coverage": 90.0, "duration_ms": 10,
    }  # fmt: skip
    test_run_id = journal.test_run(
        TestRun(iteration=0, trigger="first", passed=1, failed=1, skipped=0, suites=[suite]),
        [
            TestCase(suite="backend", name="works", status="passed"),
            TestCase(suite="backend", name="breaks", status="failed", message="Boom"),
        ],
    )
    detail = client.get(f"{API}/tests/{test_run_id}").json()
    assert [case["name"] for case in detail["cases"]] == ["works", "breaks"]
    overview = client.get(f"{API}/testing").json()
    assert (overview["executed"], overview["failed"]) == (2, 1)
    assert overview["suites"][0]["title"] == "Backend"
    counts = client.get(f"{API}/runs/{journal.run_id}").json()["counts"]
    assert (counts["tests_passed"], counts["tests_failed"]) == (1, 1)


def test_the_team(client: TestClient) -> None:
    agents = client.get(f"{API}/agents").json()
    assert len(agents) == 10
    assert {agent["state"] for agent in agents} == {"idle"}
    analyst = client.get(f"{API}/agents/product_analyst").json()
    assert analyst["instructions"]
    assert client.get(f"{API}/agents/wizard").status_code == 422


# Settings -----------------------------------------------------------------------------------------


def test_secrets_are_never_shown(client: TestClient) -> None:
    answer = client.get(f"{API}/settings")
    assert "sk-very-secret" not in answer.text
    key = next(v for v in answer.json()["environment"] if v["name"] == "FACTORY_OPENAI_API_KEY")
    assert (key["value"], key["is_set"]) == (None, True)


def test_preferences_are_validated_and_kept(client: TestClient) -> None:
    preferences = client.get(f"{API}/settings").json()["preferences"]
    preferences["limits"]["fix_iterations"] = 2
    assert client.put(f"{API}/settings", json=preferences).status_code == 200
    saved = client.get(f"{API}/settings").json()["preferences"]
    assert saved["limits"]["fix_iterations"] == 2
    preferences["limits"]["fix_iterations"] = 500
    refused = client.put(f"{API}/settings", json=preferences)
    assert refused.status_code == 422
    assert "limits.fix_iterations" in refused.json()["errors"][0]


def test_external_providers_are_not_contacted_until_allowed(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    contacted = []

    class Remote(ScriptedProvider):
        def status(self) -> ProviderStatus:
            contacted.append(self.name)
            return ProviderStatus(available=True, detail="", models=[ModelInfo("m")])

    remote = Remote([], external=True)
    monkeypatch.setattr(system, "create_provider", lambda _name, _settings: remote)
    preferences = Preferences()
    assert not any(p.status.available for p in system.providers(settings, preferences))
    assert contacted == []
    preferences.permissions.external_providers = True
    assert all(p.status.available for p in system.providers(settings, preferences))


# Protection ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({}, 201),
        ({"Origin": "http://127.0.0.1:8400"}, 201),
        ({"Origin": "http://localhost:5180"}, 201),
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "null"}, 403),
        ({"Host": "evil.example"}, 400),
    ],
)
def test_only_our_own_pages_give_orders(
    client: TestClient, headers: dict[str, str], status: int
) -> None:
    assert client.post(f"{API}/projects", json=PROJECT, headers=headers).status_code == status


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"name": " "}, "name"),
        ({"specification": "An app"}, "specification"),
        ({"specification": "x" * 20_001}, "specification"),
        ({"technologies": ["x"] * 13}, "technologies"),
    ],
)
def test_projects_are_validated(client: TestClient, change: dict[str, object], field: str) -> None:
    answer = client.post(f"{API}/projects", json={**PROJECT, **change})
    assert answer.status_code == 422
    assert answer.json()["errors"][0].startswith(field)


def test_huge_requests_are_refused(client: TestClient) -> None:
    big = {**PROJECT, "constraints": "x" * 300_000}
    assert client.post(f"{API}/projects", json=big).status_code == 413


def test_errors_explain_themselves(client: TestClient) -> None:
    missing = client.get(f"{API}/runs/run_nothing")
    assert (missing.status_code, missing.json()["detail"]) == (
        404,
        "Run run_nothing does not exist",
    )
    assert client.get(f"{API}/nothing/here").status_code == 404


def test_the_interface_is_served_with_its_pages(client: TestClient) -> None:
    for path in ("/", "/projects/prj_1", "/../../etc/passwd"):
        answer = client.get(path)
        assert "Factory" in answer.text
        assert "frame-ancestors 'none'" in answer.headers["content-security-policy"]
    assert client.get("/assets/app.js").text == "console.log(1)"


def test_two_platforms_do_not_share_their_data(platform: Platform, settings: Settings) -> None:
    platform.open()
    try:
        with pytest.raises(ConflictError, match="already using"):
            Platform(settings).open()
    finally:
        platform.close()


def test_the_answers_of_the_api_have_a_schema(client: TestClient) -> None:
    document = client.get(f"{API}/openapi.json").json()
    untyped = []
    for path, methods in document["paths"].items():
        for method, operation in methods.items():
            answer = operation["responses"].get("200") or operation["responses"].get("201") or {}
            json_answer = answer.get("content", {}).get("application/json")
            if json_answer is not None and not json_answer["schema"]:
                untyped.append(f"{method} {path}")
    assert untyped == []


def test_a_journal_is_all_the_platform_needs(platform: Platform) -> None:
    platform.open()
    try:
        assert RunJournal(platform.database, add_run(platform.database).run_id).run().number == 1
    finally:
        platform.close()
