"""Command line: start the platform, prepare this machine, or build an application from here."""

import argparse
import logging
import sys
import threading
from pathlib import Path

import uvicorn

from ai_factory import __version__, system
from ai_factory.agents.profiles import display_name
from ai_factory.api import queries
from ai_factory.api.app import create_app
from ai_factory.config import LOCAL_HOST, Settings
from ai_factory.demo import DEMO_NAME, DEMO_SPECIFICATION, DEMO_TECHNOLOGIES
from ai_factory.domain.errors import FactoryError
from ai_factory.domain.states import RunActivity, RunState
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.persistence.models import Application, Event, Project
from ai_factory.platform import Platform
from ai_factory.sandbox.toolchain import ToolchainManager

_GOODBYE_SECONDS = 5
_MARKS = {"success": "✓", "error": "✗", "warning": "!", "info": "·"}


def main() -> None:
    arguments = _parser().parse_args()
    settings = Settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s: %(message)s")
    for chatty in ("httpx2", "alembic"):
        logging.getLogger(chatty).setLevel(logging.WARNING)
    try:
        sys.exit(_COMMANDS[arguments.command](settings, arguments))
    except FactoryError as error:
        sys.exit(f"Error: {error}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-factory", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    commands.add_parser("serve", help="start the platform and its interface")
    commands.add_parser("doctor", help="check what this machine has and what is missing")
    commands.add_parser("setup", help="install the pinned dependencies of generated applications")
    run = commands.add_parser("run", help="build an application from a specification file")
    run.add_argument("specification", type=Path, help="text file, exactly what you want built")
    run.add_argument("--name", help="name of the project (default: the name of the file)")
    commands.add_parser("demo", help="build the personal finance application of the demonstration")
    return parser


def _serve(settings: Settings, _: argparse.Namespace) -> int:
    print(f"AI Software Factory {__version__} on http://{LOCAL_HOST}:{settings.port}")
    uvicorn.run(
        create_app(Platform(settings)),
        host=LOCAL_HOST,
        port=settings.port,
        log_level=settings.log_level.lower(),
        access_log=False,
        timeout_graceful_shutdown=_GOODBYE_SECONDS,
    )
    return 0


def _doctor(settings: Settings, _: argparse.Namespace) -> int:
    platform = Platform(settings)
    platform.database.migrate()
    components = system.components(platform)
    platform.database.close()
    for item in components:
        print(f"{'✓' if item.ready else '✗'} {item.name}\n    {item.detail}")
    return 0 if all(item.ready for item in components) else 1


def _setup(settings: Settings, _: argparse.Namespace) -> int:
    settings.prepare()
    toolchain = ToolchainManager(settings.home).build(print)
    print(f"{len(toolchain.manifest.packages)} pinned packages in {toolchain.root}")
    return 0


def _run(settings: Settings, arguments: argparse.Namespace) -> int:
    file: Path = arguments.specification
    if not file.is_file():
        raise FactoryError(f"There is no file {file}")
    name = arguments.name or file.stem.replace("-", " ").replace("_", " ").capitalize()
    return _build(settings, Project(name=name, specification=file.read_text(encoding="utf-8")))


def _demo(settings: Settings, _: argparse.Namespace) -> int:
    return _build(
        settings,
        Project(
            name=DEMO_NAME,
            specification=DEMO_SPECIFICATION,
            technologies=DEMO_TECHNOLOGIES,
            is_demo=True,
        ),
    )


def _build(settings: Settings, project: Project) -> int:
    """Start a run and tell its story until it stops. Ctrl+C leaves it ready to continue."""
    platform = Platform(settings)
    platform.open()
    try:
        with platform.database.write() as session:
            session.add(project)
        run = platform.service.create(project.id)
        print(f"{project.name}, run {run.id} with {run.model}")
        return _follow(platform, run.id)
    except KeyboardInterrupt:
        print("Interrupted. It continues the next time the platform starts")
        return 130
    finally:
        platform.close()


def _follow(platform: Platform, run_id: str) -> int:
    journal, last, pause = RunJournal(platform.database, run_id), 0, threading.Event()
    moving = {RunActivity.QUEUED.value, RunActivity.RUNNING.value}
    while True:
        busy = journal.run().activity in moving
        with platform.database.read() as session:
            events = queries.events(session, after=last, run_id=run_id)
        for event in events:
            print(_line(event), flush=True)
            last = event.seq
        if not busy and not events:
            return _summary(platform, journal)
        pause.wait(0.5)


def _line(event: Event) -> str:
    who = display_name(event.agent) if event.agent else ""
    return f"{event.at:%H:%M:%S} {_MARKS[event.level]} {who:22} {event.message}"


def _summary(platform: Platform, journal: RunJournal) -> int:
    run = journal.run()
    minutes, seconds = divmod(round(run.active_seconds), 60)
    print(f"\n{run.state.upper()} after {minutes} min {seconds} s")
    if run.error:
        print(run.error)
    with platform.database.read() as session:
        application = session.query(Application).filter_by(run_id=run.id).one_or_none()
    if application is not None:
        package = platform.settings.deliveries_dir / application.archive
        print(f"{application.name} {application.version} ({application.status}): {package}")
    return 0 if run.state == RunState.COMPLETED.value else 1


_COMMANDS = {"serve": _serve, "doctor": _doctor, "setup": _setup, "run": _run, "demo": _demo}


if __name__ == "__main__":
    main()
