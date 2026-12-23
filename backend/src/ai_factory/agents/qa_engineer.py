"""Quality assurance: how to prove each criterion, and who is wrong when a test fails."""

import json

from ai_factory.agents.answers import ask_structured
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import Workbench, question
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.requirements import (
    AcceptanceCriterion,
    Draft,
    FunctionalRequirement,
    LongText,
    RequirementsSpec,
)
from ai_factory.quality.acceptance import AcceptancePlan, interface_tests
from ai_factory.quality.failures import Failure
from ai_factory.quality.oracle import Scalar
from ai_factory.quality.rehearsal import (
    RESTART,
    missing_figures,
    needs_scenario,
    only_seen,
    review_acceptance,
    review_scenario,
)
from ai_factory.quality.scenario_code import acceptance_path, compile_acceptance
from ai_factory.quality.scenarios import (
    AcceptanceDraft,
    ManualCheckDraft,
    ScenarioDraft,
    describe_operations,
)
from ai_factory.workspace.files import Change

ROLE = AgentRole.QA_ENGINEER

_GUIDE = """\
Decide how to prove each criterion. There are three ways:

1. "scenarios": calls to the real API that prove how the data behaves. The criteria marked with \
[scenario] need one. Each scenario starts with an empty database, so create first everything it \
needs.
   - "operation": one of the operations listed above.
   - "record": for get, update and delete, the saved record they act on, like "$food". \
Otherwise null.
   - "values": fields for create and update (update sends all of them again), or filters and \
parameters. A reference takes the name of a saved record, like "$food".
   - "save_as": name for a created record that later steps need, like "$food". Otherwise null.
   - "checks": values the answer must have. Paths look like: amount, [0].amount, length, \
by_category[category=Food].total. Calculate the expected values from the data you created.
   - To prove that something is rejected, send the wrong value and expect 422 (invalid data), \
409 (repeated, or still in use) or 404 (does not exist).
2. "interface": behaviour that only exists on the screen, such as a dialog, a message or a chart. \
Copy the exact names of the tests that prove it. A test proves only what its name says, on the \
page of its name.
3. "manual": what no test proves, with the reason. A criterion without a proof is better than a \
criterion with a false one.

Use the example values of the criterion and fixed dates. Keep scenarios short."""

EXAMPLE = {
    "scenarios": [
        {
            "criterion": "AC-9.1",
            "title": "Spending of a month",
            "steps": [
                {
                    "operation": "create_author",
                    "record": None,
                    "values": [{"name": "name", "value": "Ursula"}],
                    "expect_status": 201,
                    "save_as": "$ursula",
                    "checks": [],
                },
                {
                    "operation": "create_book",
                    "record": None,
                    "values": [
                        {"name": "title", "value": "Lavinia"},
                        {"name": "status", "value": "available"},
                        {"name": "price", "value": 12.5},
                        {"name": "acquired_on", "value": "2026-03-10"},
                        {"name": "author_id", "value": "$ursula"},
                    ],
                    "expect_status": 201,
                    "save_as": None,
                    "checks": [],
                },
                {
                    "operation": "get_monthly_acquisitions",
                    "record": None,
                    "values": [{"name": "month", "value": "2026-03"}],
                    "expect_status": 200,
                    "save_as": None,
                    "checks": [
                        {"path": "total_spent", "equals": 12.5},
                        {"path": "by_author[author=Ursula].total_spent", "equals": 12.5},
                    ],
                },
            ],
        }
    ],
    "interface": [{"criterion": "AC-9.2", "tests": ["Books: asks before deleting a book"]}],
    "manual": [],
}


def write_scenarios(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    requirement: FunctionalRequirement,
    *,
    known: AcceptanceDraft | None = None,
    task_id: str | None = None,
) -> AcceptanceDraft:
    """Proofs for the criteria of one requirement. What cannot be proved is left unverified.

    An answer is good when it settles some criterion. The next question is only about the others.
    ``known`` are proofs from before: the valid ones are not asked for again.
    """
    criteria = requirements.criteria_for(requirement.id)
    kept = AcceptanceDraft(scenarios=[], interface=[], manual=[])
    problems: list[str] = []
    if known is not None:
        _keep_valid(blueprint, kept, known.model_copy(update={"manual": []}), criteria)
    left = _unanswered(kept, criteria)
    doubted: set[str] = set()
    while left:
        asked = left

        def review(draft: AcceptanceDraft, asked: list[AcceptanceCriterion] = asked) -> list[str]:
            excuses = {
                c.id
                for c in asked
                if needs_scenario(c)
                and c.id not in doubted
                and any(m.criterion == c.id for m in draft.manual)
            }
            doubted.update(excuses)
            draft.manual = [m for m in draft.manual if m.criterion not in excuses]
            pending = _keep_valid(blueprint, kept, draft, criteria)
            problems[:] = review_proofs(blueprint, _about(draft, pending), pending)
            return problems if len(pending) == len(asked) else []

        try:
            ask_structured(
                bench.gateway,
                question(
                    ROLE,
                    f"Acceptance scenarios of {requirement.id}",
                    _question(blueprint, requirement, asked, problems),
                    task_id=task_id,
                    max_output_tokens=6000,
                ),
                AcceptanceDraft,
                review,
                choices=_valid_values(blueprint, asked),
            )
        except AgentOutputError as error:
            lost = [criterion.id for criterion in asked]
            kept.manual += [ManualCheckDraft(criterion=c, reason=NO_VALID_TEST) for c in lost]
            bench.journal.event(
                "tests",
                f"No valid test for {', '.join(lost)}: it will count as unverified",
                level="warning",
                agent=ROLE,
                task_id=task_id,
                data={"issues": error.issues[:10]},
            )
        left = _unanswered(kept, criteria)
    return kept


def _question(
    blueprint: Blueprint,
    requirement: FunctionalRequirement,
    criteria: list[AcceptanceCriterion],
    problems: list[str],
) -> str:
    listed = "\n".join(
        f"{c.id}{' [scenario]' if needs_scenario(c) else ''} {c.sentence}" for c in criteria
    )
    tests = "\n".join(f"- {name}" for name in interface_tests(blueprint))
    parts = [
        f"{requirement.id} {requirement.title}: {requirement.description}",
        f"Criteria:\n{listed}",
        f"The application stores and answers this:\n{describe_operations(blueprint)}",
        f"Interface tests that exist:\n{tests}",
        _GUIDE,
        f"Example of another application, a library:\n{json.dumps(EXAMPLE)}",
    ]
    if problems:
        listed = "\n".join(f"- {problem}" for problem in problems[:8])
        parts.append(f"A previous answer had these problems:\n{listed}")
    parts.append(f"Answer for every criterion: {', '.join(c.id for c in criteria)}.")
    return "\n\n".join(parts)


def _valid_values(
    blueprint: Blueprint, criteria: list[AcceptanceCriterion]
) -> dict[str, list[str]]:
    return {
        "criterion": [c.id for c in criteria],
        "InterfaceEvidenceDraft.criterion": [c.id for c in criteria if not needs_scenario(c)],
        "tests": list(interface_tests(blueprint)),
        "operation": [endpoint.operation for endpoint in blueprint.endpoints],
    }


def review_proofs(
    blueprint: Blueprint, draft: AcceptanceDraft, criteria: list[AcceptanceCriterion]
) -> list[str]:
    """What is wrong with the proofs of the criteria of one requirement."""
    return [
        *review_acceptance(
            blueprint, draft, [c.id for c in criteria], list(interface_tests(blueprint))
        ),
        *(
            f"{criterion} depends on the data, and the tests of the interface use prepared data. "
            "Prove it with a scenario."
            for criterion in only_seen(draft, criteria)
        ),
        *(
            issue
            for criterion in criteria
            for scenario in draft.scenarios
            if scenario.criterion == criterion.id
            for issue in missing_figures(criterion, scenario)
        ),
    ]


NO_VALID_TEST = "The QA Engineer did not manage to write a valid test for it"


_MOST_SCENARIOS = 6
"""Of one requirement. A few that matter are worth more than many that repeat each other."""


def _keep_valid(
    blueprint: Blueprint,
    kept: AcceptanceDraft,
    draft: AcceptanceDraft,
    criteria: list[AcceptanceCriterion],
) -> list[AcceptanceCriterion]:
    """Add to ``kept`` the valid proofs of an answer. Returns the criteria that have none yet."""
    tests = interface_tests(blueprint)
    most = max(1, _MOST_SCENARIOS // len(criteria))
    for criterion in _unanswered(kept, criteria):
        scenarios = [s for s in draft.scenarios if s.criterion == criterion.id]
        coherent = [
            s
            for s in scenarios
            if not (review_scenario(blueprint, s) or missing_figures(criterion, s))
        ]
        seen = [
            item
            for item in draft.interface
            if item.criterion == criterion.id and all(name in tests for name in item.tests)
        ]
        kept.scenarios += coherent[:most]
        if coherent or not needs_scenario(criterion) or any(RESTART in i.tests for i in seen):
            kept.interface += seen[:most]
        kept.manual += [m for m in draft.manual if m.criterion == criterion.id][:1]
    return _unanswered(kept, criteria)


def _unanswered(
    kept: AcceptanceDraft, criteria: list[AcceptanceCriterion]
) -> list[AcceptanceCriterion]:
    answered = {s.criterion for s in kept.scenarios} | {i.criterion for i in kept.interface}
    answered |= {m.criterion for m in kept.manual}
    return [criterion for criterion in criteria if criterion.id not in answered]


def _about(draft: AcceptanceDraft, criteria: list[AcceptanceCriterion]) -> AcceptanceDraft:
    """The part of an answer that deals with these criteria."""
    ids = {criterion.id for criterion in criteria}
    return AcceptanceDraft(
        scenarios=[s for s in draft.scenarios if s.criterion in ids],
        interface=[i for i in draft.interface if i.criterion in ids],
        manual=[m for m in draft.manual if m.criterion in ids],
    )


# When a test fails --------------------------------------------------------------------------------


class RecalculationDraft(Draft):
    calculation: LongText
    value: Scalar


def recalculate(
    bench: Workbench,
    blueprint: Blueprint,
    scenario: ScenarioDraft,
    step_index: int,
    path: str,
    *,
    task_id: str | None = None,
) -> Scalar:
    """Work out one figure again from the data, without seeing who said what.

    Neither the value the test expects nor the one the application gives is in the prompt: whoever
    agrees with this independent result is right.
    """
    lines = []
    for number, step in enumerate(scenario.steps[: step_index + 1], start=1):
        values = ", ".join(f"{v.name}={v.value}" for v in step.values)
        saved = f" (saved as {step.save_as})" if step.save_as else ""
        target = f" on {step.record}" if step.record else ""
        rejected = f" -> rejected with {step.expect_status}" if step.expect_status >= 400 else ""
        lines.append(f"{number}. {step.operation}{target}: {values}{saved}{rejected}")
    prompt = (
        f"The application stores and answers this:\n{describe_operations(blueprint)}\n\n"
        "Starting with an empty database, somebody makes these requests:\n"
        + "\n".join(lines)
        + f"\n\nWhat is the value of `{path}` in the answer to request {step_index + 1}? Write "
        'the calculation step by step in "calculation" and the result in "value".'
    )
    answer = ask_structured(
        bench.gateway,
        question(ROLE, f"Independent calculation of {path}", prompt, task_id=task_id),
        RecalculationDraft,
    )
    return answer.value


class DiagnosisDraft(Draft):
    file: str
    cause: LongText
    change: LongText


def diagnose(
    bench: Workbench,
    failures: list[Failure],
    suspects: list[str],
    *,
    task_id: str | None = None,
) -> DiagnosisDraft:
    """Choose which of several files causes a failure, and say what has to change."""
    code = "\n\n".join(
        f"{path}:\n```\n{bench.files.read(path).strip()}\n```"
        for path in suspects
        if bench.files.exists(path)
    )
    explained = "\n\n".join(failure.explain() for failure in failures)
    prompt = (
        f"These tests fail:\n\n{explained}\n\nThe cause is in one of these files:\n\n{code}\n\n"
        'The tests are right. Find the cause. "file" is the path of the one file that must '
        'change, "cause" explains why the test fails and "change" tells its developer exactly '
        "what to change."
    )

    def review(draft: DiagnosisDraft) -> list[str]:
        if draft.file in suspects:
            return []
        return [f"'file' must be one of: {', '.join(suspects)}."]

    return ask_structured(
        bench.gateway,
        question(ROLE, f"Diagnosis of {failures[0].case.name}"[:200], prompt, task_id=task_id),
        DiagnosisDraft,
        review,
    )


# Its files ----------------------------------------------------------------------------------------


def write_tests(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    plan: AcceptancePlan,
) -> list[Change]:
    """Compile the scenarios to pytest and lock the files: from now on only QA can touch them."""
    contents = {
        acceptance_path(requirement.id): compile_acceptance(
            blueprint,
            requirement,
            requirements.criteria_for(requirement.id),
            plan.drafts[requirement.id].scenarios,
        )
        for requirement in requirements.functional
        if requirement.id in plan.drafts and plan.drafts[requirement.id].scenarios
    }
    if not contents:
        return []
    contents["backend/tests/acceptance/__init__.py"] = '"""Tests of the acceptance criteria."""\n'
    before = {path: _current(bench, path) for path in contents}
    for path, content in contents.items():
        bench.files.unlock(path)
        bench.files.write(path, content, author=ROLE)
    bench.tools.ruff("Format the acceptance tests", "check", "--fix", "--quiet", "tests/acceptance")
    bench.tools.ruff("Format the acceptance tests", "format", "--quiet", "tests/acceptance")
    bench.files.lock(list(contents))
    changes = [bench.files.describe(path, before[path], author=ROLE) for path in sorted(contents)]
    return [change for change in changes if change is not None]


def _current(bench: Workbench, path: str) -> str | None:
    return bench.files.read(path) if bench.files.exists(path) else None
