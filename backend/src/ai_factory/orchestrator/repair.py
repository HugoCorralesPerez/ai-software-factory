"""One round of corrections: from failing tests to changes that are kept or undone.

The rules that keep the loop honest and finite:

* Developers change the application, never the tests.
* A change stays only if fewer tests fail and none that passed before fails now.
* The same problem is attempted a limited number of times.
* A test can only be corrected when a second, blind calculation *and* the application agree against
  the value it expected. Every correction of a test is recorded.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from ai_factory.agents import qa_engineer
from ai_factory.agents.developers import Repair, author_of, repair_file
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import Workbench
from ai_factory.domain.errors import AgentOutputError
from ai_factory.orchestrator.project import Project
from ai_factory.persistence.models import FixAttempt
from ai_factory.quality.acceptance import CheckAddress, Revision
from ai_factory.quality.failures import Failure, analyse
from ai_factory.quality.oracle import Scalar
from ai_factory.quality.pipeline import run_application
from ai_factory.quality.rehearsal import same_value
from ai_factory.quality.results import (
    Case,
    CaseStatus,
    Report,
    SuiteName,
    SuiteResult,
)
from ai_factory.quality.suites import run_backend, run_frontend, run_pytest
from ai_factory.workspace.files import Change, digest

_FAILURES_SHOWN = 3
_WHOLE_APPLICATION = frozenset({SuiteName.SMOKE, SuiteName.E2E})


@dataclass(frozen=True)
class RoundResult:
    report: Report
    changed: bool
    """Whether anything is different from before the round: code or a corrected test."""


def repair_round(
    bench: Workbench, project: Project, report: Report, *, iteration: int, attempts_allowed: int
) -> RoundResult:
    report, changed = review_doubtful_tests(bench, project, report)
    failures = analyse(project.blueprint, bench.files, report.failures)
    orphans = [failure for failure in failures if not failure.suspects]
    if orphans:
        names = "; ".join(failure.case.name for failure in orphans[:5])
        bench.journal.event(
            "fix", f"No file written by an agent explains these failures: {names}", level="warning"
        )
    seen: set[str] = set()
    while pending := _next_group(bench, project, report, seen):
        signature = _signature(pending)
        seen.add(signature)
        earlier = [a for a in bench.journal.fix_attempts() if a.signature == signature]
        if len(earlier) >= attempts_allowed:
            bench.journal.event(
                "fix",
                f"{pending[0].case.name}: {len(earlier)} corrections did not solve it, giving up",
                level="error",
                agent=AgentRole.QA_ENGINEER,
            )
            continue
        attempt = _Attempt(bench, project, pending, iteration, signature, earlier)
        report, kept = attempt.run(report)
        changed = changed or kept
    return RoundResult(report, changed)


def can_repair(
    bench: Workbench, project: Project, report: Report, *, attempts_allowed: int
) -> bool:
    """Whether some failure still has something left to try: another correction or a second look."""
    failures = analyse(project.blueprint, bench.files, report.failures)
    if any(_doubtful_check(bench, project, failure.case) for failure in failures):
        return True
    attempts = Counter(attempt.signature for attempt in bench.journal.fix_attempts())
    return any(attempts[_signature(group)] < attempts_allowed for group in _groups(failures))


def still_passes(bench: Workbench, project: Project, report: Report, path: str) -> bool:
    """Whether a change that is not about a failing test leaves the tests as they were."""
    newer = _run_again(bench, project, report, path)
    return _severity(newer) <= _severity(report) and not _broken(report, newer)


def _groups(failures: list[Failure]) -> list[list[Failure]]:
    """Failures that probably have the same cause, the ones with a clear culprit first."""
    groups: dict[tuple[str, ...], list[Failure]] = {}
    for failure in failures:
        if failure.suspects:
            groups.setdefault(failure.suspects, []).append(failure)
    return sorted(groups.values(), key=lambda group: len(group[0].suspects))


def _next_group(
    bench: Workbench, project: Project, report: Report, seen: set[str]
) -> list[Failure]:
    """The next failures to correct, read again from the last results.

    A correction can solve the tests of another file, or show what was behind their first error.
    """
    groups = _groups(analyse(project.blueprint, bench.files, report.failures))
    return next((group for group in groups if _signature(group) not in seen), [])


def _signature(failures: list[Failure]) -> str:
    return digest("|".join(sorted(failure.signature for failure in failures)))


def _still_fails(report: Report, case: Case) -> bool:
    return any(failure.identity == case.identity for failure in report.failures)


@dataclass
class _Attempt:
    bench: Workbench
    project: Project
    failures: list[Failure]
    iteration: int
    signature: str
    earlier: list[FixAttempt]

    def run(self, report: Report) -> tuple[Report, bool]:
        """Try to correct the cause. Returns the new report and whether the change was kept."""
        path, diagnosis = self._diagnose()
        unit = self.project.unit(path)
        author = author_of(unit)
        self.bench.journal.event(
            "fix",
            f"Correcting {path}: {self.failures[0].case.name}",
            agent=author,
            task_id=self.project.owner_id(path),
            data={"failures": [f.case.name for f in self.failures], "diagnosis": diagnosis},
        )
        original = self.bench.files.read(path) if self.bench.files.exists(path) else None
        repair = Repair(
            failures=_explain(self.failures),
            diagnosis="\n\n".join([diagnosis, *self._lessons(path)]).strip(),
            related=tuple(s for s in self.failures[0].suspects if s != path)[:2],
        )
        try:
            change = repair_file(self.bench, self.project.order(unit), repair)
        except AgentOutputError as error:
            self.bench.files.restore(path, original)
            self._record(path, author, diagnosis, "rejected", str(error))
            return report, False
        if change is None:
            self._record(path, author, diagnosis, "unchanged", "The file came back identical")
            return report, False
        newer = _run_again(self.bench, self.project, report, path, self.failures)
        outcome, result = _judge(report, newer, self.failures)
        if outcome == "reverted":
            self.bench.files.restore(path, original)
            self._record(path, author, diagnosis, outcome, result)
            return report, False
        self.bench.journal.file_change(
            change,
            origin="agent",
            reason=f"Correction {self.iteration}: {self.failures[0].case.name}",
            task_id=self.project.owner_id(path),
        )
        self._record(path, author, diagnosis, outcome, result)
        return newer, True

    def _diagnose(self) -> tuple[str, str]:
        """File to change and why. With a single suspect there is nothing to ask."""
        suspects = list(self.failures[0].suspects)
        if len(suspects) == 1:
            return suspects[0], ""
        try:
            draft = qa_engineer.diagnose(
                self.bench,
                self.failures[:_FAILURES_SHOWN],
                suspects,
                task_id=self.project.task_id("QA-2"),
            )
        except AgentOutputError:
            tried = {attempt.path for attempt in self.earlier}
            return next((s for s in suspects if s not in tried), suspects[0]), ""
        return draft.file, f"{draft.cause}\n{draft.change}"

    def _lessons(self, path: str) -> list[str]:
        """What was already tried without success, so that it is not tried again."""
        return [
            "An earlier correction did not work and was undone"
            + (f". It was based on this idea: {attempt.diagnosis}" if attempt.diagnosis else ".")
            + f" Result: {attempt.result}"
            for attempt in self.earlier
            if attempt.path == path
        ]

    def _record(
        self, path: str, author: AgentRole, diagnosis: str, outcome: str, result: str
    ) -> None:
        self.bench.journal.fix_attempt(
            FixAttempt(
                task_id=self.project.owner_id(path),
                iteration=self.iteration,
                signature=self.signature,
                agent=author,
                path=path,
                failure=_explain(self.failures),
                diagnosis=diagnosis,
                outcome=outcome,
                result=result,
            )
        )
        self.bench.journal.event(
            "fix",
            f"{path}: {result}",
            level="success"
            if outcome == "fixed"
            else "info"
            if outcome == "improved"
            else "warning",
            agent=author,
            task_id=self.project.owner_id(path),
            data={"outcome": outcome},
        )


def _run_again(
    bench: Workbench,
    project: Project,
    report: Report,
    path: str,
    targets: Sequence[Failure] = (),
) -> Report:
    """Repeat the suites that a change can affect: those of its half of the application, and the
    ones that use it from a browser when that is where the problem was seen.

    The next phase runs every test again anyway.
    """
    tools = bench.tools.for_task(project.owner_id(path))
    half = run_backend if path.startswith("backend/") else run_frontend
    newer = report.updated(half(tools, bench.files, project.blueprint))
    if any(failure.case.suite in _WHOLE_APPLICATION for failure in targets):
        build = newer.suite(SuiteName.BUILD)
        newer = newer.updated(run_application(tools, project.blueprint, build))
    return newer.with_criteria(project.acceptance.evidence(project.blueprint))


def _explain(failures: list[Failure]) -> str:
    shown = "\n\n".join(failure.explain() for failure in failures[:_FAILURES_SHOWN])
    hidden = len(failures) - _FAILURES_SHOWN
    return f"{shown}\n\n(and {hidden} more like these)" if hidden > 0 else shown


def _judge(before: Report, after: Report, targets: list[Failure]) -> tuple[str, str]:
    """Decide whether a change deserves to stay."""
    broken = _broken(before, after)
    if broken:
        return "reverted", f"Undone: it broke {len(broken)} tests that passed ({broken[0]})"
    if _severity(after) >= _severity(before):
        return "reverted", "Undone: the same tests keep failing"
    left = sum(_still_fails(after, failure.case) for failure in targets)
    if left == 0:
        return "fixed", "Kept: the tests that failed pass now"
    return "improved", f"Kept: it helps, but {left} of {len(targets)} tests still fail"


def _broken(before: Report, after: Report) -> list[str]:
    passed_before = {c.identity for c in before.cases if c.status is CaseStatus.PASSED}
    return [c.name for c in after.failures if c.identity in passed_before]


def _severity(report: Report) -> tuple[int, int]:
    """Lower is better. Tests that cannot even run are worse than any number of failures."""
    unloadable = sum(case.blocks_others for case in report.failures)
    return len(report.unfinished) + unloadable, len(report.failures)


# Doubtful tests -----------------------------------------------------------------------------------


def review_doubtful_tests(
    bench: Workbench, project: Project, report: Report
) -> tuple[Report, bool]:
    """Work out again the expected figures of the reports that seem to be wrong.

    Everything else in an acceptance test was already compared with the contract. The value of a
    report is the one thing the QA Engineer calculated alone, so it gets a second opinion.
    """
    changed = False
    for case in report.failures:
        address = _doubtful_check(bench, project, case)
        if address is None:
            continue
        project.acceptance.recalculated.append(address.key)
        value = _second_opinion(bench, project, address)
        if value is None or same_value(value, project.acceptance.check(address).equals):
            continue
        newer = _with_corrected_test(bench, project, report, case, address=address, value=value)
        if newer is not None:
            report, changed = newer, True
    return report, changed


def _doubtful_check(bench: Workbench, project: Project, case: Case) -> CheckAddress | None:
    """The check of a report behind a failure, unless it has already been worked out twice."""
    if case.suite is not SuiteName.ACCEPTANCE:
        return None
    source = bench.files.read(case.file)
    address = project.acceptance.find_report_check(project.blueprint, source, case)
    if address is None or address.key in project.acceptance.recalculated:
        return None
    return address


def _second_opinion(bench: Workbench, project: Project, address: CheckAddress) -> Scalar:
    try:
        return qa_engineer.recalculate(
            bench,
            project.blueprint,
            project.acceptance.scenario(address),
            address.step,
            project.acceptance.check(address).path,
            task_id=project.task_id("QA-2"),
        )
    except AgentOutputError:
        return None


def _with_corrected_test(
    bench: Workbench,
    project: Project,
    report: Report,
    case: Case,
    *,
    address: CheckAddress,
    value: Scalar,
) -> Report | None:
    """Correct the test only if the application, which nobody consulted, gives the same value."""
    original = project.acceptance
    check = original.check(address)
    project.acceptance = original.with_value(address, value)
    changes = _publish(bench, project)
    newer = report.updated(_judged_by_pytest(bench, project))
    if any(c.identity == case.identity and c.line == case.line for c in newer.failures):
        project.acceptance = original
        _publish(bench, project)
        return None
    reason = (
        "An independent calculation and the application agree on this value; the one in the test "
        "was a mistake of the QA Engineer"
    )
    project.acceptance.revisions.append(
        Revision(
            test=f"{case.file}::{case.name}",
            path=check.path,
            before=check.equals,
            after=value,
            reason=reason,
        )
    )
    task_id = project.task_id("QA-1")
    bench.journal.file_changes(
        changes, origin="agent", reason=f"Corrected test: {case.name}", task_id=task_id
    )
    bench.journal.event(
        "tests",
        f"Corrected test {case.name}: {check.path} is {value}, not {check.equals}",
        level="warning",
        agent=AgentRole.QA_ENGINEER,
        task_id=task_id,
        data={"reason": reason},
    )
    return newer


def _publish(bench: Workbench, project: Project) -> list[Change]:
    return qa_engineer.write_tests(
        bench, project.blueprint, project.requirements, project.acceptance
    )


def _judged_by_pytest(bench: Workbench, project: Project) -> tuple[SuiteResult, ...]:
    results = run_pytest(bench.tools, bench.files)
    evidence = project.acceptance.evidence(project.blueprint)
    return Report(tuple(results)).with_criteria(evidence).suites
