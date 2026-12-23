"""The order a developer receives for one file.

Everything the author needs is selected here: the contract, what already exists and can be used,
the rules that come from the requirements and an example of the same kind. Nothing else is sent.
Small prompts are cheaper and, with small models, noticeably better.
"""

from collections.abc import Callable
from functools import cache

from ai_factory.agents.wording import shared_words
from ai_factory.domain import naming
from ai_factory.domain.blueprint import (
    Blueprint,
    Entity,
    EntityField,
    FieldType,
    Filter,
    Match,
    Page,
    Report,
    WidgetKind,
)
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.generator import conventions, python_code, typescript_code
from ai_factory.generator.scaffold import TEMPLATE_DIR
from ai_factory.generator.units import (
    FileUnit,
    UnitKind,
    form_unit,
    model_unit,
    page_unit,
    report_unit,
    schemas_unit,
    service_unit,
)
from ai_factory.workspace.files import ProjectFiles

_REFERENCE = TEMPLATE_DIR.parent / "reference" / "library"


def unit_brief(
    blueprint: Blueprint, requirements: RequirementsSpec, files: ProjectFiles, unit: FileUnit
) -> str:
    """Contract and context of a file, without the instruction to write or to fix it."""
    if unit.kind is UnitKind.REPORT:
        report = blueprint.report(unit.source)
        if report is None:
            raise ValueError(unit.source)
        return _report_brief(blueprint, files, report)
    if unit.kind is UnitKind.PAGE:
        page = next(page for page in blueprint.pages if page.name == unit.source)
        return _page_brief(blueprint, page)
    entity = blueprint.entity(unit.source)
    if entity is None:
        raise ValueError(unit.source)
    if unit.kind is UnitKind.SERVICE:
        return _service_brief(blueprint, requirements, files, entity)
    write: Callable[[Blueprint, Entity], str] = {
        UnitKind.MODEL: _model_brief,
        UnitKind.SCHEMAS: _schemas_brief,
        UnitKind.FORM: _form_brief,
    }[unit.kind]
    return write(blueprint, entity)


def example_for(blueprint: Blueprint, unit: FileUnit) -> str:
    """Code of the same kind from another project, close in complexity to what is asked."""
    library = reference_blueprint()
    example = _similar_unit(library, blueprint, unit)
    code = (_REFERENCE / example.path).read_text(encoding="utf-8")
    return (
        f"Example from another project, a library ({example.path}). Follow its structure and "
        f"style, not its content:\n```{unit.language}\n{code}```"
    )


@cache
def reference_blueprint() -> Blueprint:
    text = (_REFERENCE / "blueprint.json").read_text(encoding="utf-8")
    return Blueprint.model_validate_json(text)


def _similar_unit(library: Blueprint, blueprint: Blueprint, unit: FileUnit) -> FileUnit:
    simple, rich = library.entities
    if unit.kind is UnitKind.REPORT:
        report = blueprint.report(unit.source)
        monthly, total = library.reports
        needs_groups = report is not None and any(f.type == "list" for f in report.fields)
        return report_unit(monthly if needs_groups else total)
    if unit.kind is UnitKind.PAGE:
        page = next(page for page in blueprint.pages if page.name == unit.source)
        overview, books, authors = library.pages
        entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
        if entity is None:
            return page_unit(overview)
        return page_unit(books if entity.filters or entity.references else authors)
    entity = blueprint.entity(unit.source)
    is_simple = entity is not None and all(
        f.type in {FieldType.STRING, FieldType.TEXT} for f in entity.fields
    )
    # Filters only show in the service. A simple form with a rich example invites to copy fields.
    needs_filters = unit.kind is UnitKind.SERVICE and entity is not None and bool(entity.filters)
    chosen = simple if is_simple and not needs_filters else rich
    return {
        UnitKind.MODEL: model_unit,
        UnitKind.SCHEMAS: schemas_unit,
        UnitKind.SERVICE: service_unit,
        UnitKind.FORM: form_unit,
    }[unit.kind](chosen)


# Backend ------------------------------------------------------------------------------------------


def _model_brief(blueprint: Blueprint, entity: Entity) -> str:
    fields = "\n".join(f"- {_field_rule(blueprint, f)}" for f in entity.fields)
    unique = (
        f"\nThe combination of {', '.join(entity.unique_together)} may not repeat: add a "
        "UniqueConstraint in __table_args__."
        if entity.unique_together
        else ""
    )
    return (
        f'SQLAlchemy model `{entity.name}` with __tablename__ = "{entity.resource}": '
        f"{entity.description}\n\nColumns, after `id: Mapped[int]` (primary key):\n{fields}{unique}"
        f"\n\nColumn types of this project:\n{conventions.COLUMN_TYPES}\n\n"
        "Available: app.core.database exports Base. Do not import other models and do not define "
        "relationships."
    )


def _schemas_brief(blueprint: Blueprint, entity: Entity) -> str:
    name = entity.name
    classes = [f"`{name}Create`"]
    if entity.supports_update:
        classes.append(f"`{name}Update` (replaces the whole record, same fields as Create)")
    classes.append(f"`{name}Read` (adds id; from_attributes=True)")
    fields = "\n".join(f"- {_field_rule(blueprint, f)}" for f in entity.fields)
    return (
        f"Pydantic schemas of {entity.label_plural.lower()}: {entity.description}\n\n"
        f"Classes: {', '.join(classes)}. Put the shared fields in a base class with "
        f"str_strip_whitespace=True.\n\nFields:\n{fields}\n\n"
        f"Types of this project:\n{conventions.SCHEMA_TYPES}\n\n"
        "Available: app.core.types exports DecimalNumber and Month."
    )


def _service_brief(
    blueprint: Blueprint, requirements: RequirementsSpec, files: ProjectFiles, entity: Entity
) -> str:
    singular, name = entity.singular, entity.name
    key = entity.id_param
    functions = [
        python_code.list_signature(entity),
        (
            f"def get_{singular}(db: Session, {key}: int) -> {name}:  "
            "# raises NotFoundError when it does not exist"
        ),
    ]
    if entity.supports_create:
        functions.append(f"def create_{singular}(db: Session, data: {name}Create) -> {name}:")
    if entity.supports_update:
        functions.append(
            f"def update_{singular}(db: Session, {key}: int, data: {name}Update) -> {name}:"
        )
    if entity.supports_delete:
        functions.append(f"def delete_{singular}(db: Session, {key}: int) -> None:")
    parts = [
        f"Business logic of {entity.label_plural.lower()}: {entity.description}",
        "Functions:\n```python\n" + "\n".join(functions) + "\n```",
    ]
    if entity.filters:
        rules = "\n".join(f"- {_filter_rule(entity, f)}" for f in entity.filters)
        parts.append(f"Filters of the list; those that are None are ignored:\n{rules}")
    if entity.references:
        rules = "\n".join(_reference_rule(blueprint, f) for f in entity.references)
        parts.append(f"Before creating or updating, check that references exist:\n{rules}")
    parts.append(_order_rule(entity))
    parts.append(_existing(files, [model_unit(entity), schemas_unit(entity)]))
    parts.append(f"Available:\n{conventions.BACKEND_CORE}")
    if cases := _edge_cases(requirements, entity):
        parts.append("Special cases of the product, in case they affect this module:\n" + cases)
    return "\n\n".join(parts)


_EVERY_FIELD_HAS_A_VALUE = """\
Every field of the answer needs a value. Without matching records the figures are zero. What is \
optional in a record may be None: answer "" when a text is missing."""


def _report_brief(blueprint: Blueprint, files: ProjectFiles, report: Report) -> str:
    fields = []
    for field in report.fields:
        fields.append(f"- {field.name}: {field.description}")
        fields += [f"    - {item.name}: {item.description}" for item in field.item_fields]
    schemas = blueprint.model_copy(update={"entities": [], "reports": [report]})
    return "\n\n".join(
        [
            f"Report `{report.name}`: {report.description}",
            f"Function:\n```python\n{python_code.report_signature(report)}\n```",
            "What it returns:\n" + "\n".join(fields),
            "Schemas, already defined in app.schemas.reports; import them:\n```python\n"
            + python_code.report_schemas(schemas).split("\n\n\n", 1)[-1].strip()
            + "\n```",
            _existing(files, [model_unit(entity) for entity in blueprint.creation_order]),
            f"Available:\n{conventions.BACKEND_CORE}",
            _EVERY_FIELD_HAS_A_VALUE,
            f"How to write the queries:\n{conventions.REPORT_QUERIES}",
        ]
    )


def _field_rule(blueprint: Blueprint, field: EntityField) -> str:
    """``amount: decimal, required, at least 0.01. Money spent``."""
    parts = [f"{field.name}: {field.type.value}", "required" if field.required else "optional"]
    if field.enum_values:
        parts.append(f"one of {', '.join(field.enum_values)}")
    if field.references:
        target = blueprint.entity(field.references)
        parts.append(f"points to {target.resource}.id" if target else "")
    if field.max_length:
        parts.append(f"at most {field.max_length} characters")
    if field.minimum is not None:
        parts.append(f"at least {field.minimum:g}")
    if field.maximum is not None:
        parts.append(f"at most {field.maximum:g}")
    if field.unique:
        parts.append("unique")
    return f"{', '.join(parts)}. {field.description}"


def _filter_rule(entity: Entity, item: Filter) -> str:
    column = f"{entity.name}.{item.field}"
    condition = {
        Match.EQUALS: f"{column} == {item.param}",
        Match.FROM: f"{column} >= {item.param}",
        Match.TO: f"{column} <= {item.param} (the last value is included)",
        Match.CONTAINS: f"{column}.icontains({item.param}, autoescape=True)",
    }[item.match]
    return f"{item.param}: {condition}"


def _reference_rule(blueprint: Blueprint, field: EntityField) -> str:
    target = blueprint.entity(field.references or "")
    if target is None:
        raise ValueError(field.name)
    unless = "" if field.required else " (unless it is None)"
    return (
        f"- data.{field.name}{unless} must be the id of {naming.with_article(target.name)}, "
        f"imported from app.models.{target.resource}; otherwise raise InvalidDataError with a "
        "message for the user"
    )


def _order_rule(entity: Entity) -> str:
    if entity.date_field is not None:
        name = entity.date_field.name
        return f"Sort the list by {name}, newest first, and then by id, newest first."
    if entity.display_field is not None and entity.display_field.required:
        return f"Sort the list by {entity.display_field.name} and then by id."
    return "Sort the list by id, newest first."


def _edge_cases(requirements: RequirementsSpec, entity: Entity) -> str:
    """Those that talk about the entity. The rest would only be a distraction."""
    lines = [f"- {e.situation}: {e.expected_behavior}" for e in requirements.edge_cases]
    return "\n".join(line for line in lines if shared_words(entity.label_plural, line))


def _existing(files: ProjectFiles, units: list[FileUnit]) -> str:
    blocks = [
        f"# {unit.path.removeprefix('backend/')}\n{files.read(unit.path).strip()}"
        for unit in units
        if files.exists(unit.path)
    ]
    code = "\n\n\n".join(blocks)
    return f"Existing modules:\n```python\n{code}\n```" if blocks else ""


# Frontend -----------------------------------------------------------------------------------------


def _form_brief(blueprint: Blueprint, entity: Entity) -> str:
    name = entity.name
    controls = "\n".join(f"- {_control(blueprint, f)}" for f in entity.fields)
    lookups = [
        line
        for target in {f.references for f in entity.references}
        if (referenced := blueprint.entity(target or "")) is not None
        for line in (
            f'"../../api/{referenced.resource}":',
            *conventions.lookup_hooks(referenced),
        )
    ]
    return "\n\n".join(
        part
        for part in (
            (
                f"Form that creates and edits {naming.with_article(entity.label.lower())}. Export "
                f"`function {name}Form({{ initial, onSubmit, onCancel }}: {name}FormProps)` where "
                f"initial?: {name}, onSubmit: (input: {name}Input) => Promise<unknown> and "
                "onCancel: () => void."
            ),
            f"Fields, in this order. The labels are exact:\n{controls}",
            f"Types, from ../../api/types:\n```ts\n{_types(blueprint, [entity], [])}\n```",
            "Hooks:\n" + "\n".join(lookups) if lookups else "",
            conventions.FORM_HELPERS,
            conventions.FORM_KIT,
        )
        if part
    )


def _control(blueprint: Blueprint, field: EntityField) -> str:
    """How a field is shown, checked and sent."""
    kind = field.type
    label = f'label "{field.label}"'
    rules = ["required" if field.required else "optional, sent as null when it is empty"]
    if field.max_length:
        rules.append(f"at most {field.max_length} characters")
    if field.minimum is not None:
        rules.append(f"at least {field.minimum:g}")
    if field.maximum is not None:
        rules.append(f"at most {field.maximum:g}")
    if kind is FieldType.BOOLEAN:
        return f"{field.name}: {label}, CheckboxField with form.checkbox. {field.description}"
    control = _CONTROLS.get(kind, "TextField")
    if kind is FieldType.ENUM:
        options = ", ".join(f'"{v}" shown as "{naming.humanize(v)}"' for v in field.enum_values)
        control = f"SelectField with the options {options}"
        if not field.required:
            control += ', placeholder "None"'
    if kind is FieldType.REFERENCE:
        target = blueprint.entity(field.references or "")
        noun = naming.with_article(target.label.lower() if target else "record")
        control = (
            f'SelectField with use{field.references}Options(), placeholder "Select {noun}", '
            "sent as a number"
        )
    return f"{field.name}: {label}, {control}; {', '.join(rules)}. {field.description}"


_CONTROLS = {
    FieldType.TEXT: "TextAreaField",
    FieldType.INTEGER: 'TextField type="number" step="1", sent as a number',
    FieldType.DECIMAL: 'TextField type="number" step="0.01", sent as a number',
    FieldType.DATE: 'TextField type="date", today() by default',
    FieldType.DATETIME: 'TextField type="datetime-local"',
    FieldType.MONTH: 'TextField type="month", currentMonth() by default',
}


def _page_brief(blueprint: Blueprint, page: Page) -> str:
    entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
    entities = [e for source in page.sources if (e := blueprint.entity(source)) is not None]
    reports = [r for source in page.sources if (r := blueprint.report(source)) is not None]
    parts = [
        f"Page `{page.component}`, exported with that name. {page.purpose}",
        f'PageHeader title, exactly: "{page.title}"',
        "Content, in this order. The titles are exact and always visible:\n"
        + "\n".join(f"- {line}" for line in _widget_lines(blueprint, page)),
    ]
    if entity is not None:
        parts.append(_management_rules(entity))
    if any(report.params for report in reports):
        parts.append(_parameter_rules(blueprint, page, reports))
    parts += [
        f"Types, from ../api/types:\n```ts\n{_types(blueprint, entities, reports)}\n```",
        f"Hooks:\n{conventions.hooks_for(blueprint, page.sources)}\n{conventions.QUERY_NOTES}",
        f"{conventions.FORM_KIT}\n{conventions.PAGE_KIT}",
        conventions.FORMAT_HELPERS,
    ]
    return "\n\n".join(parts)


def _widget_lines(blueprint: Blueprint, page: Page) -> list[str]:
    shown_as = {
        WidgetKind.STAT: "StatCard with label",
        WidgetKind.BAR_CHART: "BarChart with title",
        WidgetKind.LINE_CHART: "LineChart with title",
        WidgetKind.DONUT_CHART: "DonutChart with title",
        WidgetKind.PROGRESS: "Card with a ProgressBar per item and title",
        WidgetKind.TABLE: "DataTable with caption",
    }
    lines = []
    for widget in page.widgets:
        report = blueprint.report(widget.source)
        if widget.kind is WidgetKind.FILTERS:
            lines.append(_filter_controls(blueprint, widget.source))
        elif widget.kind is not WidgetKind.FORM:
            origin = f"use{report.schema_name}" if report else widget.source
            card = (
                " inside a Card with that title"
                if report and widget.kind is WidgetKind.TABLE
                else ""
            )
            points = f". {_points(report)}" if report and widget.kind in _PLOTS else ""
            lines.append(
                f'{shown_as[widget.kind]} "{widget.title}"{card}, from {origin}: '
                f"{widget.description.rstrip('.')}{points}"
            )
    return lines


_PLOTS = {
    WidgetKind.BAR_CHART,
    WidgetKind.LINE_CHART,
    WidgetKind.DONUT_CHART,
    WidgetKind.PROGRESS,
}


def _points(report: Report) -> str:
    """Where the points of a chart are in the answer of its report."""
    lists = [f.name for f in report.fields if f.type == "list"]
    if lists:
        return f"One for each item of data.{' or data.'.join(lists)}"
    figures = ", ".join(
        f'{{ label: "{naming.humanize(f.name)}", value: data.{f.name} }}'
        for f in report.fields
        if f.type in {"integer", "decimal"}
    )
    return f"The answer has no list, so write the points one by one, those that fit: {figures}"


_PARAMETER_CONTROLS = {
    "month": ('TextField type="month"', "currentMonth()"),
    "date": ('TextField type="date"', "today()"),
    "integer": ('TextField type="number"', ""),
    "string": ("TextField", ""),
}


def _parameter_rules(blueprint: Blueprint, page: Page, reports: list[Report]) -> str:
    """Which control gives its value to each parameter, so that nobody has to guess."""
    sources = [w.source for w in page.widgets if w.kind is WidgetKind.FILTERS]
    filters = {
        item.param
        for source in sources
        if (entity := blueprint.entity(source)) is not None
        for item in entity.filters
    }
    lines = []
    for param in {p.name: p for report in reports for p in report.params}.values():
        control, first = _PARAMETER_CONTROLS[param.type]
        if param.name in filters and first:
            lines.append(
                f"- {param.name}: it is filters.{param.name}, so it has no control of its own. "
                f"That filter starts as {first}, which is also used while it is empty."
            )
        else:
            start = f"starts as {first}" if first else "starts empty, which is sent as undefined"
            lines.append(
                f'- {param.name}: {control} with label "{naming.humanize(param.name)}" in the '
                f"actions of PageHeader. It {start}."
            )
    return "Parameters of the reports, chosen by the user:\n" + "\n".join(lines)


def _filter_controls(blueprint: Blueprint, resource: str) -> str:
    entity = blueprint.entity(resource)
    if entity is None:
        raise ValueError(resource)
    controls = "".join(
        f'\n    - label "{item.label}" -> filters.{item.param}: {_filter_control(entity, item)}'
        for item in entity.filters
    )
    return (
        f"FilterBar with these controls, kept in one state object of type {entity.name}Filters. "
        f"An empty value is stored as undefined:{controls}"
    )


def _filter_control(entity: Entity, item: Filter) -> str:
    field = entity.field(item.field)
    if field is None or item.match is Match.CONTAINS:
        return "TextField"
    if field.type is FieldType.REFERENCE:
        return f'SelectField with use{field.references}Options(), placeholder "All"'
    if field.type is FieldType.ENUM:
        options = ", ".join(f'"{v}" shown as "{naming.humanize(v)}"' for v in field.enum_values)
        return f'SelectField with the options {options}, placeholder "All"'
    if field.type is FieldType.BOOLEAN:
        return 'SelectField with the options "true" shown as "Yes", "false" shown as "No"'
    types = {
        FieldType.DATE: "date",
        FieldType.DATETIME: "datetime-local",
        FieldType.MONTH: "month",
        FieldType.INTEGER: "number",
        FieldType.DECIMAL: "number",
    }
    kind = types.get(field.type)
    return f'TextField type="{kind}"' if kind else "TextField"


def _management_rules(entity: Entity) -> str:
    lower, name = entity.label.lower(), entity.name
    form = f"../components/{entity.resource}/{name}Form"
    rules = []
    if entity.supports_create:
        rules.append(
            f'- Button "New {lower}" in PageHeader. It opens a Dialog titled "New {lower}" with '
            f"{name}Form."
        )
    if entity.supports_update or entity.supports_delete:
        rules.append(
            "- The rows of the table have RowActions; its label is the name of the record."
        )
    if entity.supports_update:
        rules.append(f'- Edit opens a Dialog titled "Edit {lower}" with {name}Form and the record.')
    if entity.supports_delete:
        rules.append(
            f'- Delete opens a ConfirmDialog titled "Delete {lower}". Nothing is deleted before '
            "confirming. If the API refuses, its message is shown there."
        )
    rules += [
        (
            "- The dialog closes after saving. If saving fails, onSubmit rejects and the form "
            "shows the error by itself."
        ),
        (
            f'- {name}Form comes from "{form}" with the props initial?: {name}, onSubmit(input: '
            f"{name}Input) => Promise<unknown> and onCancel()."
        ),
        "- The table shows the fields a person needs, formatted, never raw ids.",
    ]
    return f"Management of {entity.label_plural.lower()}. The texts are exact:\n" + "\n".join(rules)


def _types(blueprint: Blueprint, entities: list[Entity], reports: list[Report]) -> str:
    subset = blueprint.model_copy(update={"entities": entities, "reports": reports})
    # The first line is the header of the file.
    return typescript_code.types(subset).split("\n\n", 1)[-1].strip()
