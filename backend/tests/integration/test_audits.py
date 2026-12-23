"""Audits against the real application: silent when it is sound, precise when it is not."""

import json

import pytest

from ai_factory.agents import code_reviewer, planner, security_auditor
from ai_factory.agents.profiles import PLATFORM
from ai_factory.persistence.database import Database
from ai_factory.quality.audit import CheckStatus, is_blocking
from ai_factory.quality.suites import run_build
from ai_factory.security.scanner import runtime_checks, static_checks
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library
from tests.support.bench import make_bench
from tests.support.fakes import ScriptedProvider
from tests.support.requirements import REQUIREMENTS

BLUEPRINT = library.load_blueprint()
SERVICE = "backend/app/services/books.py"
PAGE = "frontend/src/pages/BooksPage.tsx"
MAIN = "backend/app/main.py"


def test_a_sound_application_passes_every_check(
    database: Database, reference_tools: ProjectTools
) -> None:
    run_build(reference_tools)
    provider = ScriptedProvider(lambda _: '{"findings": []}')
    bench = make_bench(database, provider, reference_tools.root, tools=reference_tools)
    audit = security_auditor.audit_security(bench, BLUEPRINT, REQUIREMENTS, built=True)
    assert [c for c in audit.checks if c.status is not CheckStatus.PASSED] == []
    assert audit.findings == []
    assert len(audit.checks) == 10
    review = code_reviewer.review_code(
        bench, BLUEPRINT, REQUIREMENTS, planner.outline_plan(BLUEPRINT)
    )
    assert {c.status for c in review.checks} == {CheckStatus.PASSED}
    assert review.findings == []


def test_opinions_need_a_real_quote_and_never_block(
    database: Database, reference_tools: ProjectTools
) -> None:
    def opinion(evidence: str) -> str:
        finding = {
            "file": "backend/app/models/authors.py",
            "severity": "high",
            "title": "Names can be repeated",
            "evidence": evidence,
            "problem": "Two authors may have the same name.",
            "recommendation": "Make the name unique in the table.",
        }
        return json.dumps({"findings": [finding]})

    source = ProjectFiles(reference_tools.root).read("backend/app/models/authors.py")
    line = next(text for text in source.splitlines() if "name:" in text)
    answers = [opinion(f"`{line}`\n`and more`"), opinion("name = Column(String)")]
    provider = ScriptedProvider(lambda _: answers.pop(0) if answers else '{"findings": []}')
    bench = make_bench(database, provider, reference_tools.root, tools=reference_tools)
    review = code_reviewer.review_code(
        bench, BLUEPRINT, REQUIREMENTS, planner.outline_plan(BLUEPRINT)
    )
    [finding] = review.findings
    [check] = [check for check in review.checks if "by a model" in check.name]
    assert check.status is CheckStatus.PASSED
    assert "1 remark left out for quoting code that does not exist" in check.detail
    assert finding.source == "model"
    assert finding.line == source.splitlines().index(line) + 1
    assert not is_blocking(finding)


@pytest.mark.parametrize(
    ("path", "old", "new", "title"),
    [
        (
            SERVICE,
            "    db.commit()\n",
            '    db.execute(text(f"DELETE FROM books WHERE id = {1}"))\n',
            "SQL injection",
        ),
        (SERVICE, "    db.commit()\n", "    eval('1')  # noqa: S307\n", "eval"),
        (SERVICE, "    db.commit()\n", '    api_key = "abcdef123456"\n', "password in code"),
        (
            PAGE,
            "<PageHeader",
            "<p dangerouslySetInnerHTML={{ __html: '' }} /><PageHeader",
            "Raw HTML",
        ),
    ],
)
def test_unsafe_code_is_found(
    reference_tools: ProjectTools, path: str, old: str, new: str, title: str
) -> None:
    files = ProjectFiles(reference_tools.root)
    source = files.read(path)
    assert old in source
    files.write(path, source.replace(old, new, 1), author=PLATFORM)
    findings = [f for f in static_checks(reference_tools, files).findings if title in f.title]
    assert findings
    assert findings[0].path == path
    assert is_blocking(findings[0]) or findings[0].severity == "medium"


@pytest.mark.parametrize(
    ("path", "old", "new", "check", "detail"),
    [
        (
            "backend/app/core/errors.py",
            "@app.exception_handler(OverflowError)",
            "@app.exception_handler(ZeroDivisionError)",
            "Errors do not reveal internals",
            "answered 500",
        ),
        (
            "backend/app/core/errors.py",
            '"A number in the request is too large."',
            'f"Traceback: {_error}"',
            "Errors do not reveal internals",
            "details of the implementation",
        ),
        (
            SERVICE,
            "    db.add(book)\n",
            "    book.title = book.title.replace('<', '')\n    db.add(book)\n",
            "Hostile text is stored as plain text",
            "the text was altered",
        ),
        (MAIN, '    "X-Frame-Options": "DENY",\n', "", "Protection headers are sent", "x-frame"),
    ],
)
def test_unsafe_behaviour_is_found(
    reference_tools: ProjectTools, path: str, old: str, new: str, check: str, detail: str
) -> None:
    run_build(reference_tools)
    files = ProjectFiles(reference_tools.root)
    source = files.read(path)
    assert old in source
    files.write(path, source.replace(old, new, 1), author=PLATFORM)
    results = {c.name: c for c in runtime_checks(reference_tools, BLUEPRINT).checks}
    assert results[check].status is CheckStatus.FAILED
    assert detail in results[check].detail
