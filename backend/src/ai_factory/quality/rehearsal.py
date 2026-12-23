"""Rehearse acceptance scenarios against the contract before they judge the code.

A wrong test costs more than no test: it sends a developer to break something that works. Each step
is played on the contract oracle, so a scenario that expects valid data to be rejected, reads a
field that does not exist or miscounts a list goes back to its author with the reason.
"""

import math
import re

from ai_factory.domain.blueprint import Blueprint, Endpoint, Entity, Report, ReportField
from ai_factory.domain.requirements import AcceptanceCriterion
from ai_factory.quality.oracle import Answer, ContractOracle, Record, Scalar
from ai_factory.quality.scenarios import (
    AcceptanceDraft,
    CheckDraft,
    PathStep,
    ScenarioDraft,
    StepDraft,
    follow,
    parse_path,
    variable,
)

RESTART = "Application: keeps its data after a restart"
"""The one test of the whole application that proves something about the data."""

_ON_ONE_RECORD = frozenset({"retrieve", "update", "delete"})
_UNKNOWN = -1


def review_acceptance(
    blueprint: Blueprint, draft: AcceptanceDraft, criteria: list[str], interface_tests: list[str]
) -> list[str]:
    """Every criterion has a proof or a reason not to have one, and every scenario is coherent."""
    proved = [s.criterion for s in draft.scenarios] + [i.criterion for i in draft.interface]
    mentioned = set(proved) | {m.criterion for m in draft.manual}
    issues = [f"{c} has no proof yet." for c in criteria if c not in mentioned]
    issues += [f"{c} is not one of the criteria." for c in sorted(mentioned - set(criteria))]
    issues += [
        f"{item.criterion}: there is no interface test called '{name}'. Copy the exact name."
        for item in draft.interface
        for name in item.tests
        if name not in interface_tests
    ]
    for scenario in draft.scenarios:
        issues += [f"'{scenario.title}': {i}" for i in review_scenario(blueprint, scenario)]
    return issues


_DECIDED_BY_THE_API = re.compile(
    r"\d|\b(?:no|only|error|invalid|unchanged|saved?|stored?|updated?"
    r"|reject\w*|creat\w+|delet\w+|remov\w+)\b",
    re.IGNORECASE,
)


def needs_scenario(criterion: AcceptanceCriterion) -> bool:
    """Whether the outcome is a figure, a rejection or a change in the data.

    The tests of the interface answer with prepared data, so they cannot prove any of the three.
    """
    return _DECIDED_BY_THE_API.search(criterion.then) is not None


_FIGURE = re.compile(r"(?<![\w.-])\d+(?:\.\d+)?(?![\w-]|\.\d)")
_NOTHING = re.compile(r"\bno\b(?! longer)", re.IGNORECASE)


def missing_figures(criterion: AcceptanceCriterion, scenario: ScenarioDraft) -> list[str]:
    """What the criterion expects and the scenario never checks.

    A coherent scenario may still prove something else: that a list has one item, for a criterion
    that says it is empty.
    """
    if any(step.expect_status >= 400 for step in scenario.steps):
        return []
    outcome = criterion.then.replace(",", "")
    expected = {float(figure) for figure in _FIGURE.findall(outcome)}
    if _NOTHING.search(outcome):
        expected.add(0.0)
    checked = {
        float(check.equals)
        for step in scenario.steps
        for check in step.checks
        if isinstance(check.equals, (int, float))
    }
    return [
        f"{criterion.id} expects {figure:g}, and no check of its scenario has that value."
        for figure in sorted(expected - checked)
    ]


def only_seen(draft: AcceptanceDraft, criteria: list[AcceptanceCriterion]) -> list[str]:
    """Criteria that need a scenario and only have tests of the interface."""
    seen = {item.criterion for item in draft.interface if RESTART not in item.tests}
    seen -= {scenario.criterion for scenario in draft.scenarios}
    return [c.id for c in criteria if c.id in seen and needs_scenario(c)]


def review_scenario(blueprint: Blueprint, scenario: ScenarioDraft) -> list[str]:
    rehearsal = _Rehearsal(blueprint)
    issues: list[str] = []
    for number, step in enumerate(scenario.steps, start=1):
        issues += [f"step {number} ({step.operation}): {i}" for i in rehearsal.play(step)]
    if not any(step.checks or step.expect_status >= 400 for step in scenario.steps):
        issues.append("it proves nothing: check a value of an answer or expect a rejection.")
    return issues


class _StepError(ValueError):
    """Why a step cannot be played."""


class _Rehearsal:
    def __init__(self, blueprint: Blueprint) -> None:
        self._blueprint = blueprint
        self._oracle = ContractOracle(blueprint)
        self._operations = {endpoint.operation: endpoint for endpoint in blueprint.endpoints}
        self._saved: dict[str, tuple[str, int]] = {}
        """Resource and id of each record a step saved, by variable."""

    def play(self, step: StepDraft) -> list[str]:
        endpoint = self._operations.get(step.operation)
        if endpoint is None:
            return [f"there is no such operation. Use: {', '.join(sorted(self._operations))}."]
        report = self._blueprint.report(endpoint.source)
        entity = self._blueprint.entity(endpoint.source)
        try:
            if report is not None:
                return self._play_report(step, endpoint, report)
            if entity is not None:
                return self._play_resource(step, endpoint, entity)
        except _StepError as error:
            self._save(step, entity, None)
            return [str(error)]
        raise ValueError(endpoint.source)

    def _play_report(self, step: StepDraft, endpoint: Endpoint, report: Report) -> list[str]:
        answer = self._oracle.report_status(report, self._parameters(step, endpoint))
        issues = _wrong_status(step, answer)
        if not issues and step.expect_status == 200:
            for check in step.checks:
                problem = _misplaced(report, check)
                if problem:
                    issues.append(f"path '{check.path}': {problem}")
                self._resolve(check.equals)
        return issues

    def _play_resource(self, step: StepDraft, endpoint: Endpoint, entity: Entity) -> list[str]:
        answer = self._ask(step, endpoint, entity)
        self._save(step, entity, answer)
        issues = _wrong_status(step, answer)
        if issues or not step.checks:
            return issues
        if answer.body is None:
            return ["checks only apply to successful answers with content."]
        return [
            f"path '{check.path}': {problem}"
            for check in step.checks
            if (problem := self._compare(answer, check))
        ]

    def _ask(self, step: StepDraft, endpoint: Endpoint, entity: Entity) -> Answer:
        kind = endpoint.kind
        if kind == "list":
            return self._oracle.list_records(entity, self._parameters(step, endpoint))
        if kind == "create":
            return self._oracle.create(entity, self._body(step, entity))
        record_id = self._record(step, entity)
        if kind == "update":
            return self._oracle.update(entity, record_id, self._body(step, entity))
        if step.values:
            raise _StepError("it takes no values; use 'record'.")
        if kind == "retrieve":
            return self._oracle.retrieve(entity, record_id)
        return self._oracle.delete(entity, record_id)

    # What a step sends ------------------------------------------------------------------------

    def _parameters(self, step: StepDraft, endpoint: Endpoint) -> Record:
        allowed = [param.name for param in endpoint.params]
        for value in step.values:
            if value.name not in allowed:
                options = ", ".join(allowed) or "it has none"
                raise _StepError(f"'{value.name}' is not a parameter ({options}).")
        return {value.name: self._resolve(value.value) for value in step.values}

    def _body(self, step: StepDraft, entity: Entity) -> Record:
        fields = {field.name: field for field in entity.fields}
        body: Record = {}
        for item in step.values:
            field = fields.get(item.name)
            if field is None:
                raise _StepError(
                    f"'{item.name}' is not a field of {entity.name} ({', '.join(fields)})."
                )
            body[item.name] = self._resolve(item.value, resource_of=field.references)
        return body

    def _record(self, step: StepDraft, entity: Entity) -> int:
        if step.record is None:
            raise _StepError("'record' must say which saved record it acts on, such as \"$food\".")
        if step.record.startswith("$"):
            found = self._resolve(step.record, resource_of=entity.name)
            return int(found or 0)
        if step.record.isdigit() and step.expect_status == 404:
            return _UNKNOWN
        raise _StepError("'record' must be the name of a saved record, such as \"$food\".")

    def _resolve(self, value: Scalar, *, resource_of: str | None = None) -> Scalar:
        """Replace ``$name`` by the id of the record saved under that name."""
        if not (isinstance(value, str) and value.startswith("$")):
            return value
        saved = self._saved.get(variable(value))
        if saved is None:
            raise _StepError(f"{value} has not been saved by an earlier step with save_as.")
        entity, record_id = saved
        if resource_of is not None and entity != resource_of:
            raise _StepError(f"{value} is a record of {entity}, not of {resource_of}.")
        return record_id

    def _save(self, step: StepDraft, entity: Entity | None, answer: Answer | None) -> None:
        """Remember a created record. A faulty one is supposed, to keep later steps meaningful."""
        if step.save_as is None or entity is None or not step.operation.startswith("create_"):
            return
        if answer is not None and answer.status == 201:
            record_id = answer.body["id"]
        else:
            values = {v.name: v.value for v in step.values}
            record_id = self._oracle.suppose(entity, values)
        self._saved[variable(step.save_as)] = (entity.name, record_id)

    # What it expects back ---------------------------------------------------------------------

    def _compare(self, answer: Answer, check: CheckDraft) -> str | None:
        steps = self._steps(check.path)
        if steps is None:
            return "it is not a valid path."
        try:
            actual = follow(answer.body, steps)
        except (LookupError, TypeError) as error:
            return f"it is not in the answer ({_explain(error, answer.body)})."
        if isinstance(actual, dict | list):
            return "it must lead to a single value."
        expected = self._resolve(check.equals)
        if same_value(actual, expected):
            return None
        return f"the contract gives {actual!r}, not {check.equals!r}."

    def _steps(self, path: str) -> list[PathStep] | None:
        for name, (_, record_id) in sorted(self._saved.items(), key=lambda i: -len(i[0])):
            path = path.replace(f"${name}", str(record_id))
            path = path.replace(f"${name.removesuffix('_id')}", str(record_id))
        return parse_path(path)


def _wrong_status(step: StepDraft, answer: Answer) -> list[str]:
    if step.expect_status == answer.status:
        return []
    expected = f"not {step.expect_status}, because {answer.reason}"
    return [f"according to the contract it answers {answer.status}, {expected}."]


def _explain(error: Exception, body: object) -> str:
    if isinstance(body, list):
        return f"the answer is a list of {len(body)}: write [0].name or [field=value].name"
    if isinstance(body, dict):
        return f"its fields are {', '.join(body)}"
    return str(error)


def same_value(actual: Scalar, expected: Scalar) -> bool:
    """Compare like the compiled tests do: cents matter, floating point noise does not."""
    if isinstance(actual, bool) or isinstance(expected, bool):
        return actual is expected
    if isinstance(actual, int | float) and isinstance(expected, int | float):
        return math.isclose(actual, expected, abs_tol=0.005)
    return actual == expected


def _misplaced(report: Report, check: CheckDraft) -> str | None:
    """Reports are not simulated, but their shape is known."""
    steps = parse_path(check.path)
    if not steps:
        return "it is not a valid path."
    first, *rest = steps
    field = next((f for f in report.fields if f.name == first.name), None)
    if field is None:
        return f"the report has no '{first.name}' ({', '.join(f.name for f in report.fields)})."
    if field.type != "list":
        return "it is a single value, nothing can follow it." if rest else None
    return _misplaced_in_list(field, rest)


def _misplaced_in_list(field: ReportField, steps: list[PathStep]) -> str | None:
    names = [item.name for item in field.item_fields]
    if not steps:
        return f"it is a list: use {field.name}.length or {field.name}[0].{names[0]}."
    first, *rest = steps
    if first.name:
        return None if first.name == "length" and not rest else "write [0] or [field=value] first."
    if first.field and first.field not in names:
        return f"its items have no '{first.field}' ({', '.join(names)})."
    if len(rest) != 1 or rest[0].name not in names:
        return f"it must end in a field of the item ({', '.join(names)})."
    return None
