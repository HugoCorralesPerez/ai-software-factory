"""Documentation that is delivered with a generated application."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from ai_factory.documents.design import FOLDERS, endpoints_table
from ai_factory.documents.markdown import bullets, document, section, table
from ai_factory.domain import naming
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.quality.acceptance import CriterionResult, Verdict
from ai_factory.quality.results import SUITE_TITLES, CaseStatus, Report

_LINK = re.compile(r"\]\((?!https?://|#|mailto:)([^)#]+)")


@dataclass(frozen=True)
class GuideTask:
    title: str
    page: str
    steps: list[str]


@dataclass(frozen=True)
class Guide:
    introduction: str
    tasks: list[GuideTask]
    good_to_know: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Provenance:
    """How the application was made. Whoever reads its code deserves to know."""

    run_id: str
    model: str
    generated_on: str


def interface_names(blueprint: Blueprint) -> set[str]:
    """Every text a person can see on the screen and a guide may refer to."""
    names = {"Save", "Cancel", "Edit", "Delete", blueprint.app_name}
    for page in blueprint.pages:
        names |= {page.title, *(widget.title for widget in page.widgets)}
    for entity in blueprint.entities:
        lower = entity.label.lower()
        names |= {entity.label, entity.label_plural, f"New {lower}", f"Edit {lower}"}
        names.add(f"Delete {lower}")
        for item in entity.fields:
            names |= {item.label, *item.enum_values}
        names |= {item.label for item in entity.filters}
    for report in blueprint.reports:
        names |= {parameter.name.replace("_", " ") for parameter in report.params}
    return names


def picture_names(blueprint: Blueprint) -> dict[str, str]:
    """Name of the screenshot of each page, by its title."""
    return {page.title: naming.to_kebab(page.name) for page in blueprint.pages}


def derived_guide(blueprint: Blueprint) -> Guide:
    """What the contract already says about using the application. Dry, but true."""
    tasks = []
    for page in blueprint.pages:
        entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
        if entity is None:
            contents = ", ".join(f"**{widget.title}**" for widget in page.widgets)
            tasks.append(GuideTask(page.purpose, page.title, [f"Open the page to see {contents}."]))
            continue
        lower = entity.label.lower()
        one = naming.with_article(lower)
        if entity.supports_create:
            fields = ", ".join(f"**{item.label}**" for item in entity.fields)
            steps = [f"Press **New {lower}**.", f"Fill in {fields}.", "Press **Save**."]
            tasks.append(GuideTask(f"Add {one}", page.title, steps))
        if entity.supports_update:
            steps = [f"Press **Edit** in the row of the {lower}.", "Change it and press **Save**."]
            tasks.append(GuideTask(f"Change {one}", page.title, steps))
        if entity.supports_delete:
            steps = [f"Press **Delete** in the row of the {lower}.", "Confirm with **Delete**."]
            tasks.append(GuideTask(f"Remove {one}", page.title, steps))
    return Guide(blueprint.summary, tasks, [])


def user_guide(blueprint: Blueprint, guide: Guide, pictures: dict[str, str] | None = None) -> str:
    seen = "\n\n".join(f"![{title}]({path})" for title, path in (pictures or {}).items())
    tasks = "\n\n".join(
        f"### {task.title}\n\nPage: **{task.page}**\n\n"
        + "\n".join(f"{number}. {step}" for number, step in enumerate(task.steps, start=1))
        for task in guide.tasks
    )
    return document(
        f"{blueprint.app_name}: user guide",
        guide.introduction,
        section("How it looks", seen),
        section("How to", tasks),
        section("Good to know", bullets(guide.good_to_know)),
    )


def readme(
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    report: Report,
    criteria: Sequence[CriterionResult],
    provenance: Provenance,
) -> str:
    links = [
        "[User guide](docs/USER_GUIDE.md)",
        "[Requirements](docs/REQUIREMENTS.md)",
        "[Architecture](docs/ARCHITECTURE.md)",
        "[Technical guide](docs/TECHNICAL.md)",
        "[Test report](docs/reports/TESTS.md)",
        "[Audit report](docs/reports/AUDIT.md)",
    ]
    return document(
        blueprint.app_name,
        blueprint.summary,
        section(
            "What it does",
            bullets(f"**{f.title}.** {f.description}" for f in requirements.functional),
        ),
        section(
            "Requirements", "Python 3.12 or newer, Node 22.22.2, 24.15, 26 or newer, and `make`."
        ),
        section("Run it", _COMMANDS),
        section("Configuration", _CONFIGURATION),
        section("Documentation", bullets(links)),
        section("Quality", _quality(report, criteria)),
        section("Known limitations", bullets(limitations(requirements, criteria))),
        section(
            "How it was made",
            (
                "AI Software Factory generated this application on "
                f"{provenance.generated_on} with the model {provenance.model} (run "
                f"`{provenance.run_id}`). The project skeleton and the contract tests come from "
                "templates; the models, the business logic and the pages were written by the model "
                "and checked by those tests. Review it before trusting it with important data."
            ),
        ),
    )


_COMMANDS = """\
```bash
make install   # exact versions, with verified hashes
make build     # compile the interface
make start     # open http://127.0.0.1:8000
```

The compiled interface is included in the package, so `make build` is only needed after changing it.
Other commands: `make test`, `make lint`, `make dev-backend` and `make dev-frontend`."""

_CONFIGURATION = """\
Settings are optional environment variables, listed in `.env.example`. Data is stored in
`backend/data/app.db`; copy that file to back it up."""


def _quality(report: Report, criteria: Sequence[CriterionResult]) -> str:
    rows = [
        (
            SUITE_TITLES[suite.name],
            suite.status.value.replace("_", " "),
            f"{suite.count(CaseStatus.PASSED)} of {len(suite.cases)}" if suite.cases else "-",
        )
        for suite in report.suites
    ]
    verified = sum(item.verdict is Verdict.VERIFIED for item in criteria)
    return (
        table(["Suite", "Result", "Passed"], rows)
        + f"\n\nTests that passed prove {verified} of the {len(criteria)} acceptance criteria."
    )


def limitations(requirements: RequirementsSpec, criteria: Sequence[CriterionResult]) -> list[str]:
    """What the user should know before relying on the application."""
    known = [
        f"Not met: {item.sentence} ({item.reason})"
        for item in criteria
        if item.verdict is Verdict.FAILED
    ]
    known += [
        f"Not verified: {item.sentence} ({item.reason})"
        for item in criteria
        if item.verdict is Verdict.UNVERIFIED
    ]
    known += [f"Out of scope: {item}" for item in requirements.out_of_scope]
    known += [f"Assumption: {item.assumption}" for item in requirements.ambiguities]
    known.append(
        "Designed for one person on their own computer: it has no accounts or permissions."
    )
    return known


def technical_guide(blueprint: Blueprint) -> str:
    return document(
        f"{blueprint.app_name}: technical guide",
        "For whoever maintains the code. The [architecture](ARCHITECTURE.md) explains the design.",
        section("Structure", FOLDERS),
        section("How a request travels", _REQUEST_PATH),
        section("Endpoints", endpoints_table(blueprint) + "\n\n" + _DOCS),
        section("Errors", _ERRORS),
        section("Interface", _INTERFACE),
        section("Data", _DATA),
        section("Tests", _TESTS),
        section("Adding a field", _ADDING),
    )


_REQUEST_PATH = """\
1. A router in `backend/app/routers/` receives the request and validates it with a schema.
2. It calls a function of `backend/app/services/`, which contains the business rules and knows
   nothing about HTTP.
3. The service reads or writes the tables of `backend/app/models/` in the session of the request.
4. The router answers with the read schema, so only declared fields leave the server."""

_DOCS = "With the application running, the interactive documentation is at `/api/docs`."

_ERRORS = """\
Services raise the exceptions of `backend/app/core/errors.py`; one place turns them into answers:

| Status | When | Body |
| --- | --- | --- |
| 404 | the record does not exist | `{"detail": "message"}` |
| 409 | repeated record, or still used by others | `{"detail": "message"}` |
| 422 | invalid data | `{"detail": [...]}` with one entry per field, or a message |
| 500 | unexpected error; the details stay in the log of the server | `{"detail": "message"}` |"""

_INTERFACE = """\
Pages use the hooks of `frontend/src/api/`, built on React Query. After a change they invalidate
the queries, so every page shows the new data. The components of `frontend/src/components/ui/` are
the only ones that define styles."""

_DATA = """\
Tables are created when the server starts. There are no migrations: after changing a table, export
the data, delete `backend/data/app.db` and start again, or add a migration tool such as Alembic.
Amounts of money are decimals with two places, never floating point numbers."""

_TESTS = """\
- `backend/tests/unit/`: validation rules of each schema.
- `backend/tests/api/`: every endpoint against a temporary database.
- `backend/tests/acceptance/`: the acceptance criteria of the requirements.
- `frontend/src/**/*.test.tsx`: pages and forms against a simulated API."""

_ADDING = """\
Change the model, the schemas and, if it has rules, the service. Then add it to
`frontend/src/api/types.ts` and to the form and the page that show it. Run `make test`: the contract
tests tell what is missing."""


def broken_links(text: str, location: str, existing: set[str]) -> list[str]:
    """Relative links of a document that lead nowhere."""
    base = location.split("/")[:-1]
    broken = []
    for target in _LINK.findall(text):
        parts = list(base)
        for part in target.split("/"):
            if part == "..":
                parts = parts[:-1]
            elif part != ".":
                parts.append(part)
        if "/".join(parts) not in existing:
            broken.append(target)
    return broken
