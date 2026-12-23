"""Results of the test suites, in the only format the rest of the platform knows."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum


class SuiteName(StrEnum):
    BACKEND_STATIC = "backend_static"
    BACKEND = "backend"
    ACCEPTANCE = "acceptance"
    FRONTEND_STATIC = "frontend_static"
    FRONTEND = "frontend"
    BUILD = "build"
    SMOKE = "smoke"
    E2E = "e2e"


SUITE_TITLES = {
    SuiteName.BACKEND_STATIC: "Backend: lint and format",
    SuiteName.BACKEND: "Backend: unit and API tests",
    SuiteName.ACCEPTANCE: "Acceptance tests",
    SuiteName.FRONTEND_STATIC: "Frontend: types, lint, format and design",
    SuiteName.FRONTEND: "Frontend: component tests",
    SuiteName.BUILD: "Frontend: production build",
    SuiteName.SMOKE: "Running application",
    SuiteName.E2E: "End-to-end tests in a browser",
}


class CaseStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class SuiteStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    """The suite could not finish, so its result says nothing about the application."""
    NOT_RUN = "not_run"


@dataclass(frozen=True)
class Case:
    suite: SuiteName
    name: str
    status: CaseStatus
    file: str = ""
    """Path of the test, or of the file a static check complains about."""
    line: int | None = None
    duration_ms: int = 0
    message: str = ""
    details: str = ""
    frames: tuple[tuple[str, int], ...] = ()
    """Project files the error went through, the deepest one last."""
    criteria: tuple[str, ...] = ()
    blocks_others: bool = False
    """The file of a test could not be loaded, so nothing is known about the rest of its tests."""

    @property
    def identity(self) -> str:
        """What makes two results be "the same test" in two executions."""
        return f"{self.suite}:{self.file}:{self.name}"


@dataclass(frozen=True)
class SuiteResult:
    name: SuiteName
    status: SuiteStatus
    cases: tuple[Case, ...] = ()
    duration_ms: int = 0
    coverage: float | None = None
    """Percentage of lines executed, only when it was measured."""
    reason: str = ""
    """Why the suite did not run or could not finish."""

    @property
    def failures(self) -> list[Case]:
        return [case for case in self.cases if case.status is CaseStatus.FAILED]

    def count(self, status: CaseStatus) -> int:
        return sum(case.status is status for case in self.cases)

    @classmethod
    def from_cases(
        cls,
        name: SuiteName,
        cases: Sequence[Case],
        *,
        duration_ms: int,
        coverage: float | None = None,
    ) -> "SuiteResult":
        failed = any(case.status is CaseStatus.FAILED for case in cases)
        return cls(
            name=name,
            status=SuiteStatus.FAILED if failed else SuiteStatus.PASSED,
            cases=tuple(cases),
            duration_ms=duration_ms,
            coverage=coverage,
        )

    @classmethod
    def error(cls, name: SuiteName, reason: str, *, duration_ms: int = 0) -> "SuiteResult":
        return cls(name=name, status=SuiteStatus.ERROR, duration_ms=duration_ms, reason=reason)

    @classmethod
    def not_run(cls, name: SuiteName, reason: str) -> "SuiteResult":
        return cls(name=name, status=SuiteStatus.NOT_RUN, reason=reason)


@dataclass(frozen=True)
class Report:
    """Every suite that was run at one moment."""

    suites: tuple[SuiteResult, ...] = field(default_factory=tuple)

    @property
    def cases(self) -> list[Case]:
        return [case for suite in self.suites for case in suite.cases]

    @property
    def failures(self) -> list[Case]:
        return [case for suite in self.suites for case in suite.failures]

    @property
    def ok(self) -> bool:
        """Everything ran and nothing failed. A suite that did not run is not a pass."""
        return bool(self.suites) and all(s.status is SuiteStatus.PASSED for s in self.suites)

    @property
    def unfinished(self) -> list[SuiteResult]:
        stopped = {SuiteStatus.ERROR, SuiteStatus.NOT_RUN}
        return [suite for suite in self.suites if suite.status in stopped]

    def suite(self, name: SuiteName) -> SuiteResult | None:
        return next((suite for suite in self.suites if suite.name is name), None)

    def updated(self, newer: Sequence[SuiteResult]) -> "Report":
        """The same report with some suites replaced by a later execution."""
        latest = {suite.name: suite for suite in newer}
        kept = [latest.pop(suite.name, suite) for suite in self.suites]
        order = list(SuiteName)
        return Report(
            tuple(sorted([*kept, *latest.values()], key=lambda suite: order.index(suite.name)))
        )

    def with_criteria(self, evidence: dict[str, tuple[str, ...]]) -> "Report":
        """Note on each case the criteria it proves. ``evidence`` maps test names to criteria."""

        def note(case: Case) -> Case:
            criteria = evidence.get(f"{case.file}::{case.name}")
            return replace(case, criteria=criteria) if criteria else case

        return Report(
            tuple(
                replace(suite, cases=tuple(note(case) for case in suite.cases))
                for suite in self.suites
            )
        )
