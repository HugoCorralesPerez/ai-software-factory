"""Requirements -> blueprint of the application."""

import json
import re
from collections.abc import Callable
from functools import cache

from ai_factory.agents.answers import ask_structured
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import ProjectBrief, Workbench, question
from ai_factory.domain import naming
from ai_factory.domain.blueprint import (
    Blueprint,
    DataModelDraft,
    Decision,
    Entity,
    InterfaceDraft,
    Report,
    ReportsDraft,
    Review,
    build_entities,
    build_pages,
    build_reports,
    normalise_currency,
)
from ai_factory.domain.requirements import Draft, RequirementsSpec
from ai_factory.domain.technologies import kept_in_the_browser
from ai_factory.generator.scaffold import TEMPLATE_DIR
from ai_factory.security.injection import as_data

ROLE = AgentRole.ARCHITECT

DATA_MODEL_GUIDE = """\
Design the entities: the records that people type in and the application stores. Everything that \
is worked out from them, such as summaries, charts and balances, is designed in the next step. \
Give each entity the fields that the requirements need and no others: every extra field is one \
more thing to fill in.

- Field types: string (short text), text (long text), integer, decimal (money and measures), \
boolean, date (a day), datetime, month (a calendar month, "YYYY-MM"), enum (one of a fixed list; \
fill enum_values), reference (link to another entity; put its name in "references" and end the \
field name in _id).
- When the user can add their own options, make them an entity and use a reference. When the list \
never changes, use an enum.
- "required" is false only when leaving the field empty makes sense. "unique" is true when two \
records may not have the same value. "unique_together" lists the fields whose combination may not \
repeat, for example one price per product and month; otherwise it is empty.
- "minimum" and "maximum" limit numbers: an amount that must be positive has minimum 0.01.
- "filters" are the ways the user narrows the list: "equals" for a reference or enum, "from" and \
"to" (two filters) for a range of dates or numbers, "contains" to search in text. Add the ones \
the requirements ask for.
- Do not define id, creation dates, totals, balances or anything that can be calculated."""

REPORTS_GUIDE = """\
Design the reports: figures the application calculates from the stored records.

- Each report answers with one object. Its fields are figures, or lists of items ("list" with \
item_fields) for tables and charts.
- Put together in one report the figures that are shown together and depend on the same \
parameters. Do not define reports that only list records: that already exists.
- "params" are what the user chooses to see the figures: the month, the first and the last day, or \
a number of days.
- The description is the specification for the developer: say exactly which records count, naming \
the stored fields and their values, how each figure is calculated, in which order lists come, and \
what is returned when there is no data.
- Every figure always has a value, never null. With nothing to count it is 0, or the item is left \
out of the list.
- Figures for each category, product or person go in a list with one item for each of them.
- A list that feeds a chart has one text field (the category or the month) and its numbers.
- If the application needs no calculated figures, the list of reports is empty."""

INTERFACE_GUIDE = """\
Design the pages.

- Each resource is managed in one page with a "table" widget and a "form" widget whose source is \
the resource. Add a "filters" widget when the resource has filters.
- Reports are shown with "stat" (one figure), "bar_chart", "donut_chart", "line_chart" (evolution \
in time), "progress" (used part of a limit) or "table". Their source is the name of the report. \
Every report appears in at least one widget.
- The title of a widget is the text the user reads above it. The description says which field of \
the report it shows.
- The first page has the route "/" and shows what matters most. The title of a page is also its \
entry in the menu: one or two words.
- "currency" is the ISO code used for amounts of money, or null when there is no money. Use the \
currency of the requirements, or "USD" if they do not mention any.
- "overview" explains the application in two or three sentences. "decisions" are the choices of \
this design that somebody could question, with their reason. "risks" are its weak points. They \
talk about the design as it is above: everything under "The application stores" is stored."""


def design(
    bench: Workbench,
    brief: ProjectBrief,
    requirements: RequirementsSpec,
    *,
    feedback: str = "",
    task_id: str | None = None,
) -> Blueprint:
    """Three small steps. Each one is validated against the previous ones before going on."""
    context = _requirements_text(requirements, brief, feedback)
    notes: list[str] = []

    data_model = ask_structured(
        bench.gateway,
        question(
            ROLE,
            "Data model",
            f"{context}\n\n{DATA_MODEL_GUIDE}\n\nExample, for a library:\n{example('data')}",
            task_id=task_id,
            max_output_tokens=6000,
        ),
        DataModelDraft,
        lambda draft: _issues(lambda review: build_entities(draft, review)),
    )
    review = Review()
    entities = build_entities(data_model, review)
    notes += review.notes
    stored = describe_entities(entities)

    reports_draft = ask_structured(
        bench.gateway,
        question(
            ROLE,
            "Reports",
            f"{context}\n\nThe application stores:\n{stored}\n\n{REPORTS_GUIDE}\n\n"
            f"Example, for a library:\n{example('reports')}",
            task_id=task_id,
            max_output_tokens=6000,
        ),
        ReportsDraft,
        lambda draft: _issues(lambda review: build_reports(draft, entities, review)),
    )
    review = Review()
    reports = build_reports(reports_draft, entities, review)
    notes += review.notes

    interface = ask_structured(
        bench.gateway,
        question(
            ROLE,
            "Pages and decisions",
            f"{context}\n\nThe application stores:\n{stored}\n\n"
            f"It calculates:\n{describe_reports(reports)}\n\n{INTERFACE_GUIDE}\n\n"
            f"Example, for a library:\n{example('interface')}",
            task_id=task_id,
            max_output_tokens=6000,
        ),
        InterfaceDraft,
        lambda draft: [
            *_issues(lambda review: build_pages(draft, entities, reports, review)),
            *_misplaced_data(draft),
        ],
    )
    review = Review()
    pages = build_pages(interface, entities, reports, review)
    currency = normalise_currency(interface.currency, review)
    notes += review.notes
    for note in notes:
        bench.journal.event("design", note, agent=ROLE, task_id=task_id)

    name = application_name(requirements.product_name or brief.name)
    return Blueprint(
        app_name=name,
        slug=naming.slugify(name),
        summary=requirements.summary,
        overview=interface.overview,
        currency=currency,
        entities=entities,
        reports=reports,
        pages=pages,
        decisions=[Decision(**item.model_dump()) for item in interface.decisions],
        risks=interface.risks,
    )


def _issues(build: Callable[[Review], object]) -> list[str]:
    review = Review()
    build(review)
    return review.issues


def _misplaced_data(draft: InterfaceDraft) -> list[str]:
    texts = {f"The decision '{item.title}'": item.decision for item in draft.decisions}
    texts |= {f"The risk '{item}'": item for item in draft.risks}
    return [
        f"{what} supposes that data is kept in the browser. The server keeps it in SQLite."
        for what, text in texts.items()
        if kept_in_the_browser(text)
    ]


def application_name(raw: str) -> str:
    """A name that is safe in titles, file names and code."""
    cleaned = " ".join(re.sub(r"[^\w\s-]", " ", raw).replace("_", " ").split())
    return cleaned[:40].strip(" -") or "Application"


def _requirements_text(requirements: RequirementsSpec, brief: ProjectBrief, feedback: str) -> str:
    lines = [f"Product: {requirements.product_name}. {requirements.summary}", "", "Requirements:"]
    for item in requirements.functional:
        lines.append(f"{item.id} ({item.priority}) {item.title}: {item.description}")
        lines += [f"  {c.id} {c.sentence}" for c in requirements.criteria_for(item.id)]
    lines += ["", "Assumptions:"]
    lines += [f"- {item.assumption}" for item in requirements.ambiguities]
    lines += ["", "Special cases:"]
    lines += [f"- {item.situation}: {item.expected_behavior}" for item in requirements.edge_cases]
    text = "\n".join(lines)
    if brief.constraints:
        text += "\n\nConstraints of the customer:\n" + as_data("constraints", brief.constraints)
    if feedback:
        text += (
            "\n\nThe customer rejected the previous design with this comment. Solve it:\n"
            + as_data("customer_comment", feedback)
        )
    return text


def describe_entities(entities: list[Entity]) -> str:
    lines = []
    for entity in entities:
        lines.append(f"- {entity.name} (resource: {entity.resource}): {entity.description}")
        for field in entity.fields:
            kind = field.type.value
            if field.enum_values:
                kind += f": {', '.join(field.enum_values)}"
            if field.references:
                kind += f" to {field.references}"
            optional = "" if field.required else ", optional"
            lines.append(f"    {field.name} ({kind}{optional}): {field.description}")
        if entity.filters:
            lines.append(f"    filters: {', '.join(item.param for item in entity.filters)}")
    return "\n".join(lines)


def describe_reports(reports: list[Report]) -> str:
    if not reports:
        return "no reports"
    lines = []
    for report in reports:
        params = ", ".join(p.name for p in report.params)
        lines.append(f"- {report.name}({params}): {report.description}")
        for field in report.fields:
            items = ", ".join(i.name for i in field.item_fields)
            lines.append(f"    {field.name}{f' [{items}]' if items else ''}: {field.description}")
    return "\n".join(lines)


@cache
def example(part: str) -> str:
    """The reference application, in the shape of a draft."""
    path = TEMPLATE_DIR.parent / "reference" / "library" / "blueprint.json"
    blueprint = Blueprint.model_validate_json(path.read_text(encoding="utf-8"))
    source = blueprint.model_dump(mode="json", exclude_computed_fields=True)
    drafts: dict[str, type[Draft]] = {
        "data": DataModelDraft,
        "reports": ReportsDraft,
        "interface": InterfaceDraft,
    }
    model = drafts[part]
    draft = model.model_validate({key: source[key] for key in model.model_fields})
    return json.dumps(draft.model_dump(mode="json"), ensure_ascii=False)
