"""Requirements, architecture and plan."""

from ai_factory.agents.profiles import display_name
from ai_factory.documents.markdown import (
    bullets,
    diagram_text,
    document,
    mermaid,
    section,
    table,
)
from ai_factory.domain.blueprint import Blueprint, Entity, EntityField, FieldType
from ai_factory.domain.plan import Plan
from ai_factory.domain.requirements import RequirementsSpec


def requirements_document(spec: RequirementsSpec) -> str:
    functional = "\n\n".join(
        f"### {item.id} {item.title}\n\n{item.description}\n\nPriority: **{item.priority}**\n\n"
        + bullets(f"**{c.id}** {c.sentence}" for c in spec.criteria_for(item.id))
        for item in spec.functional
    )
    return document(
        f"{spec.product_name}: requirements",
        spec.summary,
        section("Problem", spec.problem),
        section("Users", bullets(spec.target_users)),
        section("Functional requirements", functional),
        section(
            "Non-functional requirements",
            table(
                ["Id", "Quality", "Requirement"],
                [(n.id, n.category, n.description) for n in spec.non_functional],
            ),
        ),
        section(
            "Ambiguities and the assumptions taken",
            table(
                ["Question", "Assumption", "Impact"],
                [(a.question, a.assumption, a.impact) for a in spec.ambiguities],
            ),
        ),
        section(
            "Edge cases",
            table(
                ["Situation", "Expected behaviour"],
                [(e.situation, e.expected_behavior) for e in spec.edge_cases],
            ),
        ),
        section("Out of scope", bullets(spec.out_of_scope)),
    )


# Architecture -------------------------------------------------------------------------------------


def architecture_document(blueprint: Blueprint) -> str:
    return document(
        f"{blueprint.app_name}: architecture",
        blueprint.overview or blueprint.summary,
        section("Components", mermaid(component_diagram(blueprint))),
        section(
            "Data model",
            "\n\n".join([mermaid(data_diagram(blueprint)), *map(_entity, blueprint.entities)]),
        ),
        section("Reports", "\n\n".join(_reports(blueprint))),
        section("API", endpoints_table(blueprint)),
        section(
            "Pages",
            table(
                ["Page", "Address", "Purpose", "Contents"],
                [
                    (p.title, f"`{p.route}`", p.purpose, ", ".join(w.title for w in p.widgets))
                    for p in blueprint.pages
                ],
            ),
        ),
        section("Folders", FOLDERS),
        section(
            "Decisions",
            "\n\n".join(f"**{d.title}.** {d.decision} {d.rationale}" for d in blueprint.decisions),
        ),
        section("Risks", bullets(blueprint.risks)),
    )


FOLDERS = """\
```text
backend/
  app/
    core/       configuration, database, errors and shared types
    models/     SQLAlchemy tables, one module per resource
    schemas/    Pydantic models that validate what comes in and out
    services/   business logic, without HTTP
    routers/    HTTP endpoints, without business logic
  tests/        unit, API and acceptance tests
frontend/
  src/
    api/        typed client and React Query hooks
    components/ UI kit and one form per resource
    lib/        formats and form handling
    pages/      one component per page
docs/           requirements, architecture and quality reports
```"""


def component_diagram(blueprint: Blueprint) -> str:
    lines = ["flowchart LR", '  subgraph browser["Browser (React)"]']
    for number, page in enumerate(blueprint.pages):
        lines.append(f'    page{number}["{diagram_text(page.title)}"]')
    lines += ["  end", '  subgraph server["Server (FastAPI)"]']
    lines += [
        f'    {e.resource}["{diagram_text(e.label_plural)}<br/>{e.path}"]'
        for e in blueprint.entities
    ]
    lines += [f'    {r.name}["{diagram_text(r.label)}<br/>{r.path}"]' for r in blueprint.reports]
    lines += ["  end", '  database[("SQLite")]']
    sources = {e.resource for e in blueprint.entities} | {r.name for r in blueprint.reports}
    for number, page in enumerate(blueprint.pages):
        lines += [f"  page{number} --> {source}" for source in page.sources if source in sources]
    lines += [f"  {source} --> database" for source in sorted(sources)]
    return "\n".join(lines)


def data_diagram(blueprint: Blueprint) -> str:
    lines = ["erDiagram"]
    for entity in blueprint.entities:
        lines.append(f"  {entity.name} {{")
        lines.append("    integer id PK")
        for field in entity.fields:
            mark = " FK" if field.type is FieldType.REFERENCE else " UK" if field.unique else ""
            lines.append(f"    {field.type.value} {field.name}{mark}")
        lines.append("  }")
        for field in entity.references:
            one = "||" if field.required else "|o"
            lines.append(f"  {field.references} {one}--o{{ {entity.name} : has")
    return "\n".join(lines)


def _entity(entity: Entity) -> str:
    rows = [
        (f"`{f.name}`", f.type.value, "yes" if f.required else "no", _rules(f), f.description)
        for f in entity.fields
    ]
    text = f"### {entity.label}\n\n{entity.description}\n\n"
    text += table(["Field", "Type", "Required", "Rules", "Meaning"], rows)
    if entity.unique_together:
        names = " and ".join(f"`{name}`" for name in entity.unique_together)
        text += f"\n\nThe combination of {names} cannot be repeated."
    return text


def _rules(field: EntityField) -> str:
    rules = []
    if field.unique:
        rules.append("unique")
    if field.references:
        rules.append(f"an existing {field.references}")
    if field.enum_values:
        rules.append(" or ".join(field.enum_values))
    if field.minimum is not None:
        rules.append(f"at least {field.minimum:g}")
    if field.maximum is not None:
        rules.append(f"at most {field.maximum:g}")
    if field.max_length is not None:
        rules.append(f"up to {field.max_length} characters")
    return ", ".join(rules) or "-"


def _reports(blueprint: Blueprint) -> list[str]:
    result = []
    for report in blueprint.reports:
        rows: list[tuple[str, str, str]] = []
        for field in report.fields:
            rows.append((f"`{field.name}`", field.type, field.description))
            rows += [
                (f"`{field.name}[].{item.name}`", item.type, item.description)
                for item in field.item_fields
            ]
        text = f"### {report.label}\n\n{report.description}\n\n"
        result.append(text + table(["Value", "Type", "Meaning"], rows))
    return result


def endpoints_table(blueprint: Blueprint) -> str:
    return table(
        ["Method", "Address", "What it does", "Parameters"],
        [
            (
                e.method,
                f"`{e.path}`",
                e.summary,
                ", ".join(f"`{p.name}`" + ("" if p.required else "?") for p in e.params) or "-",
            )
            for e in blueprint.endpoints
        ],
    )


# Plan ---------------------------------------------------------------------------------------------


def plan_document(plan: Plan, spec: RequirementsSpec) -> str:
    tasks = table(
        ["Task", "Title", "Agent", "Priority", "Waits for", "Criteria"],
        [
            (
                t.key,
                t.title,
                display_name(t.agent),
                t.priority,
                ", ".join(t.depends_on) or "-",
                ", ".join(t.criteria) or "-",
            )
            for t in plan.tasks
        ],
    )
    notes = "\n\n".join(
        f"**{t.key} {t.title}.** {t.notes or t.description}"
        for t in plan.tasks
        if t.kind.is_development
    )
    coverage = [
        (c.id, c.sentence, ", ".join(t.key for t in plan.tasks if c.id in t.criteria) or "none")
        for c in spec.acceptance_criteria
    ]
    return document(
        "Development plan",
        section("Tasks", tasks),
        section("Order", mermaid(plan_diagram(plan))),
        section("Notes for the developers", notes),
        section(
            "Which task satisfies each criterion", table(["Id", "Criterion", "Tasks"], coverage)
        ),
    )


def plan_diagram(plan: Plan) -> str:
    names = {task.key: task.key.replace("-", "") for task in plan.tasks}
    lines = ["flowchart LR"]
    lines += [
        f'  {names[task.key]}["{task.key}<br/>{diagram_text(task.title)}"]' for task in plan.tasks
    ]
    for task in plan.tasks:
        lines += [f"  {names[key]} --> {names[task.key]}" for key in _direct(plan, task.key)]
    return "\n".join(lines)


def _direct(plan: Plan, key: str) -> list[str]:
    """Dependencies that are not already implied by another one. Keeps the drawing readable."""
    waits = {task.key: task.depends_on for task in plan.tasks}

    def reachable(start: str) -> set[str]:
        found: set[str] = set()
        pending = list(waits[start])
        while pending:
            current = pending.pop()
            if current not in found:
                found.add(current)
                pending += waits[current]
        return found

    implied = set().union(*(reachable(dependency) for dependency in waits[key]))
    return [dependency for dependency in waits[key] if dependency not in implied]
