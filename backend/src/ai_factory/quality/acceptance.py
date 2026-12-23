"""How each acceptance criterion is proved, and what the results of the tests say about it."""

import json
import re
from enum import StrEnum
from functools import lru_cache

from pydantic import BaseModel

from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.generator import typescript_tests
from ai_factory.quality.journeys import journeys
from ai_factory.quality.oracle import Scalar
from ai_factory.quality.rehearsal import RESTART
from ai_factory.quality.results import Case, CaseStatus, Report
from ai_factory.quality.scenario_code import acceptance_path, locate_check, scenario_tests
from ai_factory.quality.scenarios import AcceptanceDraft, CheckDraft, ScenarioDraft
from ai_factory.quality.smoke import SURVIVES

_TEST_NAME = re.compile(r'^test\("((?:[^"\\]|\\.)*)"', re.MULTILINE)


class Revision(BaseModel):
    """A test that was wrong. The only change ever made to one: a miscalculated value."""

    test: str
    path: str
    before: Scalar
    after: Scalar
    reason: str


class CheckAddress(BaseModel):
    """Where a check of a report lives inside the plan."""

    requirement: str
    scenario: int
    step: int
    check: int

    @property
    def key(self) -> str:
        return f"{self.requirement}/{self.scenario}/{self.step}/{self.check}"


class AcceptancePlan(BaseModel):
    """Everything the QA Engineer decided, by requirement."""

    drafts: dict[str, AcceptanceDraft] = {}
    revisions: list[Revision] = []
    recalculated: list[str] = []
    """Checks whose expected value was worked out a second time. Each one only once."""

    def scenario(self, address: CheckAddress) -> ScenarioDraft:
        return self.drafts[address.requirement].scenarios[address.scenario]

    def check(self, address: CheckAddress) -> CheckDraft:
        return self.scenario(address).steps[address.step].checks[address.check]

    def with_value(self, address: CheckAddress, value: Scalar) -> "AcceptancePlan":
        """A copy of the plan where one check expects something else."""
        copy = self.model_copy(deep=True)
        copy.check(address).equals = value
        return copy

    def find_report_check(
        self, blueprint: Blueprint, source: str, case: Case
    ) -> CheckAddress | None:
        """The check of a report that made a test fail, if that is what happened."""
        for requirement, draft in self.drafts.items():
            names = scenario_tests(draft.scenarios)
            if case.file != acceptance_path(requirement) or case.name not in names:
                continue
            found = locate_check(source, case.name, case.line or 0)
            if found is None or found[1] is None:
                return None
            index = names.index(case.name)
            operation = draft.scenarios[index].steps[found[0]].operation
            endpoint = next(e for e in blueprint.endpoints if e.operation == operation)
            if blueprint.report(endpoint.source) is not None:
                return CheckAddress(
                    requirement=requirement, scenario=index, step=found[0], check=found[1]
                )
        return None

    def evidence(self, blueprint: Blueprint) -> dict[str, tuple[str, ...]]:
        """Criteria that each test proves, by ``file::name``."""
        labels = interface_tests(blueprint)
        proofs: dict[str, list[str]] = {}
        for requirement, draft in self.drafts.items():
            path = acceptance_path(requirement)
            for scenario, name in zip(
                draft.scenarios, scenario_tests(draft.scenarios), strict=True
            ):
                proofs.setdefault(f"{path}::{name}", []).append(scenario.criterion)
            for item in draft.interface:
                for test in (test for label in item.tests for test in labels[label]):
                    proofs.setdefault(test, []).append(item.criterion)
        return {test: tuple(dict.fromkeys(criteria)) for test, criteria in proofs.items()}

    def reason_for_manual(self, criterion: str) -> str | None:
        return next(
            (
                item.reason
                for draft in self.drafts.values()
                for item in draft.manual
                if item.criterion == criterion
            ),
            None,
        )


def interface_tests(blueprint: Blueprint) -> dict[str, tuple[str, ...]]:
    """What is tested of the interface, and the tests (``file::name``) that do it.

    ``Books: creates a book`` is proved by a component test, which is precise, and by the same
    action in a browser against the real server, which is convincing. The last ones need the whole
    application: the screen of a phone and starting again.
    """
    return dict(_interface_tests(blueprint.model_dump_json()))


@lru_cache(maxsize=8)
def _interface_tests(blueprint_json: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    blueprint = Blueprint.model_validate_json(blueprint_json)
    travelled = [journey for journey in journeys(blueprint) if journey.proves]
    found = []
    for page in blueprint.pages:
        source = typescript_tests.page_tests(blueprint, page)
        path = f"frontend/src/pages/{page.component}.test.tsx"
        for raw in _TEST_NAME.findall(source):
            name = json.loads(f'"{raw}"')
            same = [
                journey.identity
                for journey in travelled
                if journey.name.startswith(f"{page.title}: ") and name.startswith(journey.proves)
            ]
            found.append((f"{page.title}: {name}", (f"{path}::{name}", *same)))
    found += [
        (journey.name, (journey.identity,)) for journey in journeys(blueprint) if journey.phone
    ]
    return (*found, (RESTART, (f"::{SURVIVES}",)))


class Verdict(StrEnum):
    VERIFIED = "verified"
    """At least one test proves it and all of its tests pass."""
    FAILED = "failed"
    UNVERIFIED = "unverified"
    """Nothing was executed that proves it. It may work; nobody has shown it."""


class CriterionResult(BaseModel):
    criterion: str
    requirement: str
    sentence: str
    verdict: Verdict
    tests: list[str] = []
    reason: str = ""


def verify_criteria(
    requirements: RequirementsSpec, plan: AcceptancePlan, report: Report
) -> list[CriterionResult]:
    """Judge every criterion with the tests that were really executed."""
    results = []
    for criterion in requirements.acceptance_criteria:
        proofs = [
            case
            for case in report.cases
            if criterion.id in case.criteria and case.status is not CaseStatus.SKIPPED
        ]
        failed = [case for case in proofs if case.status is CaseStatus.FAILED]
        if failed:
            verdict, reason = Verdict.FAILED, failed[0].message.partition("\n")[0]
        elif proofs:
            verdict, reason = Verdict.VERIFIED, ""
        else:
            verdict = Verdict.UNVERIFIED
            reason = plan.reason_for_manual(criterion.id) or "No test proves it"
        results.append(
            CriterionResult(
                criterion=criterion.id,
                requirement=criterion.requirement_id,
                sentence=criterion.sentence,
                verdict=verdict,
                tests=[f"{case.file}::{case.name}" for case in proofs],
                reason=reason,
            )
        )
    return results
