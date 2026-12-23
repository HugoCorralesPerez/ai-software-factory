"""Corrections with real test runs: what helps stays, what does not is undone."""

import json
from collections.abc import Callable

import pytest

from ai_factory.agents import planner, qa_engineer
from ai_factory.agents.profiles import PLATFORM
from ai_factory.agents.workbench import Workbench
from ai_factory.orchestrator.project import Project
from ai_factory.orchestrator.repair import repair_round
from ai_factory.persistence.database import Database
from ai_factory.quality.acceptance import AcceptancePlan
from ai_factory.quality.failures import analyse
from ai_factory.quality.pipeline import run_everything
from ai_factory.quality.results import Report, SuiteName
from ai_factory.quality.scenarios import AcceptanceDraft
from ai_factory.quality.suites import run_backend
from ai_factory.workspace.tools import ProjectTools
from tests.support import library
from tests.support.bench import make_bench
from tests.support.fakes import ScriptedProvider
from tests.support.requirements import REQUIREMENTS

BLUEPRINT = library.load_blueprint()
SERVICE = "backend/app/services/authors.py"
MONTHLY = "backend/app/services/reports/monthly_acquisitions.py"
PAGE = "frontend/src/pages/AuthorsPage.tsx"
DIAGNOSIS = json.dumps({"file": SERVICE, "cause": "Wrong order", "change": "Sort by the name"})
CALCULATION = '{"calculation": "One book of 12.5", "value": 12.5}'


def spending(total: float) -> AcceptancePlan:
    text = json.dumps(qa_engineer.EXAMPLE).replace("AC-9.1", "AC-2.1")
    draft = AcceptanceDraft.model_validate_json(text)
    draft.interface = []
    draft.scenarios[0].steps[-1].checks[0].equals = total
    return AcceptancePlan(drafts={"FR-2": draft})


class Lab:
    """The reference application, a scripted developer and everything needed to repair it."""

    def __init__(self, bench: Workbench, provider: ScriptedProvider, total: float = 12.5) -> None:
        self.bench = bench
        self.provider = provider
        plan = planner.outline_plan(BLUEPRINT)
        self.project = Project(REQUIREMENTS, BLUEPRINT, plan, {}, spending(total))
        qa_engineer.write_tests(bench, BLUEPRINT, REQUIREMENTS, self.project.acceptance)

    def spoil(self, path: str, old: str, new: str) -> str:
        """Introduce a defect and return the right content."""
        good = self.bench.files.read(path)
        assert old in good
        self.bench.files.write(path, good.replace(old, new, 1), author=PLATFORM)
        return good

    def test(self) -> Report:
        return Report(tuple(run_backend(self.bench.tools, self.bench.files, BLUEPRINT)))

    def test_everything(self) -> Report:
        return run_everything(self.bench.tools, self.bench.files, BLUEPRINT)


@pytest.fixture
def make_lab(database: Database, reference_tools: ProjectTools) -> Callable[..., Lab]:
    def make(*answers: str, total: float = 12.5) -> Lab:
        provider = ScriptedProvider(answers)
        bench = make_bench(database, provider, reference_tools.root, tools=reference_tools)
        return Lab(bench, provider, total)

    return make


def fenced(code: str) -> str:
    return f"```python\n{code}\n```"


def test_a_good_correction_is_kept(make_lab: Callable[..., Lab]) -> None:
    lab = make_lab()
    good = lab.spoil(SERVICE, "order_by(Author.name)", "order_by(Author.id)")
    lab.provider.will_answer(DIAGNOSIS, fenced(good))
    result = repair_round(lab.bench, lab.project, lab.test(), iteration=1, attempts_allowed=3)
    assert result.changed
    assert result.report.failures == []
    attempt = lab.bench.journal.fix_attempts()[0]
    assert (attempt.path, attempt.outcome) == (SERVICE, "fixed")
    assert "order" in attempt.failure


def test_the_failures_are_read_again_after_each_correction(make_lab: Callable[..., Lab]) -> None:
    lab = make_lab()
    good = lab.spoil(SERVICE, "    return author\n", "    return Author()\n")
    report = lab.test()
    accused = {failure.suspects for failure in analyse(BLUEPRINT, lab.bench.files, report.failures)}
    assert len(accused) > 1, "one defect that seems to be several"
    lab.provider.will_answer(DIAGNOSIS, fenced(good))
    result = repair_round(lab.bench, lab.project, report, iteration=1, attempts_allowed=3)
    assert result.report.failures == []
    assert [attempt.outcome for attempt in lab.bench.journal.fix_attempts()] == ["fixed"]


def test_a_problem_only_a_browser_can_see(make_lab: Callable[..., Lab]) -> None:
    lab = make_lab()
    good = lab.spoil(
        PAGE, "<PageHeader", '<div className="w-[900px]">Wide</div>\n      <PageHeader'
    )
    report = lab.test_everything()
    assert {case.suite for case in report.failures} == {SuiteName.E2E}
    lab.provider.will_answer(json.dumps({"file": PAGE, "cause": "Too wide", "change": "Narrow"}))
    lab.provider.will_answer(fenced(good))
    result = repair_round(lab.bench, lab.project, report, iteration=1, attempts_allowed=3)
    assert result.changed
    assert result.report.failures == []
    assert lab.bench.journal.fix_attempts()[0].outcome == "fixed"


def test_the_author_is_told_what_the_rules_say(make_lab: Callable[..., Lab]) -> None:
    """Seen in a real run: the browser said 'Invalid Date' and nobody saw where it came from."""
    lab = make_lab()
    page = "frontend/src/pages/BooksPage.tsx"
    good = lab.bench.files.read(page)
    wrong = good.replace("formatDate", "formatMonth")
    lab.bench.files.write(page, wrong, author=PLATFORM)
    lab.provider.will_answer(fenced(good))
    result = repair_round(
        lab.bench, lab.project, lab.test_everything(), iteration=1, attempts_allowed=1
    )
    assert result.report.failures == []
    assert "'acquired_on' is a day" in lab.provider.requests[-1].messages[0].content


def test_a_correction_that_breaks_something_else_is_undone(make_lab: Callable[..., Lab]) -> None:
    lab = make_lab()
    good = lab.spoil(SERVICE, "order_by(Author.name)", "order_by(Author.id)")
    spoiled = lab.bench.files.read(SERVICE)
    # Changing an author that does not exist would seem to work. Only the tests look at that.
    worse = good.replace(
        "author = get_author(db, author_id)\n    for",
        "author = db.get(Author, author_id) or Author(id=author_id)\n    for",
    )
    assert worse != good
    lab.provider.will_answer(DIAGNOSIS, fenced(worse))
    result = repair_round(lab.bench, lab.project, lab.test(), iteration=1, attempts_allowed=3)
    assert not result.changed
    assert lab.bench.files.read(SERVICE) == spoiled
    assert lab.bench.journal.fix_attempts()[0].outcome == "reverted"


def test_the_same_failure_is_not_attempted_for_ever(make_lab: Callable[..., Lab]) -> None:
    lab = make_lab()
    lab.spoil(SERVICE, "order_by(Author.name)", "order_by(Author.id)")
    spoiled = lab.bench.files.read(SERVICE)
    lab.provider.will_answer(DIAGNOSIS, fenced(spoiled), DIAGNOSIS, fenced(spoiled))
    report = lab.test()
    for iteration in (1, 2, 3):
        repair_round(lab.bench, lab.project, report, iteration=iteration, attempts_allowed=2)
    assert [a.outcome for a in lab.bench.journal.fix_attempts()] == ["unchanged", "unchanged"]
    assert "An earlier correction did not work" in lab.provider.requests[-1].messages[0].content


def test_a_miscalculated_test_is_corrected_with_two_witnesses(
    make_lab: Callable[..., Lab],
) -> None:
    lab = make_lab(CALCULATION, total=99)
    before = {path: lab.bench.files.read(path) for path in (SERVICE, MONTHLY)}
    result = repair_round(lab.bench, lab.project, lab.test(), iteration=1, attempts_allowed=3)
    assert result.changed
    assert result.report.failures == []
    assert [(r.before, r.after) for r in lab.project.acceptance.revisions] == [(99, 12.5)]
    assert {path: lab.bench.files.read(path) for path in before} == before


def test_a_right_test_is_never_adapted_to_the_code(make_lab: Callable[..., Lab]) -> None:
    lab = make_lab()
    good = lab.spoil(MONTHLY, "total_spent=sum(", "total_spent=2 * sum(")
    lab.provider.will_answer(CALCULATION, fenced(good))
    result = repair_round(lab.bench, lab.project, lab.test(), iteration=1, attempts_allowed=3)
    assert lab.project.acceptance.revisions == []
    assert result.report.failures == []
    assert lab.bench.files.read(MONTHLY) == good
    assert lab.bench.files.tampered() == []
