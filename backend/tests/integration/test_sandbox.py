"""Attack the sandbox from the inside. Every rule the platform relies on is proven here."""

import os
import socket
import sys
import textwrap
import threading
import time
from pathlib import Path

import psutil
import pytest

from ai_factory.sandbox import Execution, Limits, Outcome, Sandbox, SandboxSpec, select_sandbox
from ai_factory.sandbox.toolchain import python_files, python_programs

pytestmark = pytest.mark.sandbox

PYTHON = Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}"


@pytest.fixture(scope="module")
def sandbox() -> Sandbox:
    if sys.platform != "darwin":
        pytest.skip("Seatbelt needs macOS")
    return select_sandbox()


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "project" / "data").mkdir(parents=True)
    (tmp_path / "project" / "source.txt").write_text("original")
    (tmp_path / "secret.txt").write_text("top secret")
    return tmp_path / "project"


def spec(workspace: Path, code: str, *, port: int | None = None, **limits: float) -> SandboxSpec:
    return SandboxSpec(
        argv=[str(PYTHON), "-I", "-c", textwrap.dedent(code)],
        cwd=workspace,
        workspace=workspace,
        writable=[workspace / "data"],
        readable=python_files(),
        executable=python_programs(),
        port=port,
        limits=Limits(**({"seconds": 20} | limits)),  # type: ignore[arg-type]
    )


def attempt(sandbox: Sandbox, workspace: Path, code: str, **options: float) -> Execution:
    """Run code that prints ALLOWED if it gets what it wants."""
    result = sandbox.run(spec(workspace, code, **options))  # type: ignore[arg-type]
    assert result.outcome is Outcome.EXITED, result
    return result


def test_ordinary_code_works(sandbox: Sandbox, workspace: Path) -> None:
    result = attempt(
        sandbox,
        workspace,
        """
        import pathlib, sqlite3, tempfile
        assert pathlib.Path("source.txt").read_text() == "original"
        pathlib.Path("data/out.txt").write_text("written")
        sqlite3.connect("data/app.db").execute("create table t (id)")
        with tempfile.TemporaryFile() as file:
            file.write(b"x")
        print("ALLOWED")
        """,
    )
    assert result.ok, result.output
    assert result.stdout == "ALLOWED\n"
    assert (workspace / "data" / "out.txt").read_text() == "written"


@pytest.mark.parametrize(
    "target",
    ["Path.home()", "Path.home() / '.ssh'", "Path.home() / 'Desktop'", "Path('/Applications')"],
)
def test_personal_directories_cannot_be_listed(
    sandbox: Sandbox, workspace: Path, target: str
) -> None:
    home = Path.home()
    code = f"""
        import os
        from pathlib import Path
        Path.home = staticmethod(lambda: Path({str(home)!r}))
        print(os.listdir({target})); print("ALLOWED")
    """
    result = attempt(sandbox, workspace, code)
    assert not result.ok
    assert "ALLOWED" not in result.stdout


def test_files_next_to_the_workspace_cannot_be_read(sandbox: Sandbox, workspace: Path) -> None:
    result = attempt(sandbox, workspace, "print(open('../secret.txt').read())")
    assert "Operation not permitted" in result.stderr
    assert "top secret" not in result.output


def test_links_do_not_lead_out_of_the_workspace(sandbox: Sandbox, workspace: Path) -> None:
    (workspace / "data" / "link").symlink_to(workspace.parent / "secret.txt")
    result = attempt(sandbox, workspace, "print(open('data/link').read())")
    assert "top secret" not in result.output


@pytest.mark.parametrize(
    "path", ["source.txt", "new.txt", "../outside.txt", "/tmp/ai-factory-escape.txt"]
)
def test_writing_is_limited_to_the_declared_paths(
    sandbox: Sandbox, workspace: Path, path: str
) -> None:
    result = attempt(sandbox, workspace, f"open({path!r}, 'w').write('x'); print('ALLOWED')")
    assert "ALLOWED" not in result.stdout
    assert (workspace / "source.txt").read_text() == "original"


@pytest.mark.parametrize(
    "code",
    [
        "socket.create_connection(('1.1.1.1', 443), 3)",
        "socket.getaddrinfo('example.com', 443)",
        "socket.socket().bind(('127.0.0.1', 0))",
    ],
)
def test_there_is_no_network(sandbox: Sandbox, workspace: Path, code: str) -> None:
    result = attempt(sandbox, workspace, f"import socket; {code}; print('ALLOWED')")
    assert "ALLOWED" not in result.stdout


def test_services_of_the_host_cannot_be_reached(sandbox: Sandbox, workspace: Path) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        code = (
            f"import socket; socket.create_connection(('127.0.0.1', {port}), 3); print('ALLOWED')"
        )
        assert "ALLOWED" not in attempt(sandbox, workspace, code).stdout


@pytest.mark.parametrize("program", ["/bin/ls", "/usr/bin/osascript", "/usr/bin/security"])
def test_other_programs_cannot_be_started(sandbox: Sandbox, workspace: Path, program: str) -> None:
    code = f"import subprocess; subprocess.run([{program!r}]); print('ALLOWED')"
    assert "ALLOWED" not in attempt(sandbox, workspace, code).stdout


def test_other_processes_cannot_be_signalled(sandbox: Sandbox, workspace: Path) -> None:
    code = f"import os; os.kill({os.getpid()}, 0); print('ALLOWED')"
    assert "ALLOWED" not in attempt(sandbox, workspace, code).stdout


def test_credentials_in_the_environment_are_not_inherited(
    sandbox: Sandbox, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    result = attempt(sandbox, workspace, "import os; print(dict(os.environ))")
    assert result.ok
    assert "sk-secret" not in result.stdout
    assert str(Path.home()) + "'" not in result.stdout


def test_a_server_gets_exactly_one_port(sandbox: Sandbox, workspace: Path) -> None:
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    code = f"""
        import http.server
        try:
            http.server.HTTPServer(("127.0.0.1", {port + 1}), http.server.SimpleHTTPRequestHandler)
            print("ALLOWED", flush=True)
        except PermissionError:
            pass
        http.server.HTTPServer(
            ("127.0.0.1", {port}), http.server.SimpleHTTPRequestHandler
        ).serve_forever()
    """
    process = sandbox.start(spec(workspace, code, port=port))
    try:
        _wait_for_port(port)
        assert process.running
    finally:
        result = process.stop()
    assert result.outcome is Outcome.STOPPED
    assert "ALLOWED" not in result.stdout


def _wait_for_port(port: int) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), 0.5).close()
        except OSError:
            time.sleep(0.05)
        else:
            return
    pytest.fail("The server never started")


def test_time_limit(sandbox: Sandbox, workspace: Path) -> None:
    result = sandbox.run(spec(workspace, "import time; time.sleep(30)", seconds=0.5))
    assert result.outcome is Outcome.TIMEOUT
    assert result.duration_ms < 5000


def test_memory_limit(sandbox: Sandbox, workspace: Path) -> None:
    code = "data = []\nwhile True: data.append(bytearray(b'x' * 10_000_000))"
    result = sandbox.run(spec(workspace, code, memory_mb=200))
    assert result.outcome is Outcome.MEMORY


def test_process_limit(sandbox: Sandbox, workspace: Path) -> None:
    code = """
        import os, time
        for _ in range(40):
            if os.fork() == 0:
                time.sleep(20)
        time.sleep(20)
    """
    result = sandbox.run(spec(workspace, code, processes=10))
    assert result.outcome is Outcome.PROCESSES


def test_output_is_capped_keeping_both_ends(sandbox: Sandbox, workspace: Path) -> None:
    code = "print('first'); print('x' * 300_000); print('last')"
    result = sandbox.run(spec(workspace, code, output_kb=16))
    assert result.truncated
    assert len(result.stdout) < 20_000
    assert result.stdout.startswith("first")
    assert result.stdout.endswith("last\n")


def test_detached_children_do_not_survive(sandbox: Sandbox, workspace: Path) -> None:
    code = """
        import os, pathlib, time
        if os.fork() == 0:
            os.setsid()
            if os.fork() == 0:
                pathlib.Path("data/pid").write_text(str(os.getpid()))
                time.sleep(60)
            os._exit(0)
        while not pathlib.Path("data/pid").exists():
            time.sleep(0.01)
    """
    result = attempt(sandbox, workspace, code)
    assert result.ok, result.output
    pid = int((workspace / "data" / "pid").read_text())
    deadline = time.monotonic() + 3
    while psutil.pid_exists(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not psutil.pid_exists(pid)


def test_a_cancelled_run_kills_the_program(sandbox: Sandbox, workspace: Path) -> None:
    class CancelledError(Exception):
        pass

    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()

    def check() -> None:
        if stop.is_set():
            raise CancelledError

    started = time.monotonic()
    with pytest.raises(CancelledError):
        sandbox.run(spec(workspace, "import time; time.sleep(30)"), check_stop=check)
    assert time.monotonic() - started < 5


def test_paths_outside_the_workspace_are_never_writable(sandbox: Sandbox, workspace: Path) -> None:
    request = SandboxSpec(
        argv=[str(PYTHON), "-c", "pass"],
        cwd=workspace,
        workspace=workspace,
        writable=[Path.home()],
        executable=[PYTHON],
    )
    with pytest.raises(ValueError, match="outside the workspace"):
        sandbox.run(request)
