"""The application blueprint: a complete, checked contract of the application to build.

The Software Architect describes *what is specific* to the product (entities, reports, pages) in
three small drafts. Everything that follows from convention (endpoint paths, schema names, file
locations, form labels) is derived here, once. Backend, frontend, tests and documentation are all
generated against this object, so they can be developed independently and still fit together.
"""

import keyword
import re
from collections.abc import Iterable
from enum import StrEnum
from functools import cached_property
from typing import Annotated, Literal

from pydantic import BaseModel, Field, computed_field

from ai_factory.domain import naming
from ai_factory.domain.requirements import Draft, LongText, ShortText

# --------------------------------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------------------------------


class FieldType(StrEnum):
    STRING = "string"
    TEXT = "text"
    INTEGER = "integer"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    MONTH = "month"
    ENUM = "enum"
    REFERENCE = "reference"


class Match(StrEnum):
    EQUALS = "equals"
    FROM = "from"
    TO = "to"
    CONTAINS = "contains"


class Operation(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class WidgetKind(StrEnum):
    STAT = "stat"
    BAR_CHART = "bar_chart"
    LINE_CHART = "line_chart"
    DONUT_CHART = "donut_chart"
    PROGRESS = "progress"
    TABLE = "table"
    FORM = "form"
    FILTERS = "filters"


ParamType = Literal["string", "integer", "date", "month"]
ReportFieldType = Literal["string", "integer", "decimal", "boolean", "date", "month", "list"]
ItemFieldType = Literal["string", "integer", "decimal", "boolean", "date", "month"]

ORDERED_TYPES = frozenset(
    {FieldType.INTEGER, FieldType.DECIMAL, FieldType.DATE, FieldType.DATETIME, FieldType.MONTH}
)
TEXT_TYPES = frozenset({FieldType.STRING, FieldType.TEXT})
NUMERIC_TYPES = frozenset({FieldType.INTEGER, FieldType.DECIMAL})
MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"

# Managed by the application itself, never typed in by a user.
_SYSTEM_FIELDS = frozenset({"id", "created_at", "updated_at"})
_RESERVED_FIELDS = frozenset({"metadata", "registry", "query", "model_config", "model_fields"})
_RESERVED_RESOURCES = frozenset({"reports", "health", "core", "types", "client"})
_CALCULATED = re.compile(
    r"(?:\w+_)?(?:chart|dashboard|graph|overview|statistic|summary)|balance|total"
)

# --------------------------------------------------------------------------------------------------
# Drafts: what the architect agent fills in
# --------------------------------------------------------------------------------------------------


class FieldDraft(Draft):
    name: ShortText
    type: FieldType
    required: bool
    unique: bool
    description: ShortText
    enum_values: Annotated[list[ShortText], Field(max_length=10)]
    references: str | None
    minimum: float | None
    maximum: float | None
    max_length: int | None


class FilterDraft(Draft):
    field: ShortText
    match: Match


class EntityDraft(Draft):
    name: ShortText
    description: ShortText
    fields: Annotated[list[FieldDraft], Field(min_length=1, max_length=12)]
    unique_together: Annotated[list[ShortText], Field(max_length=3)]
    operations: Annotated[list[Operation], Field(max_length=3)]
    filters: Annotated[list[FilterDraft], Field(max_length=6)]


class DataModelDraft(Draft):
    entities: Annotated[list[EntityDraft], Field(min_length=1, max_length=8)]


class ReportParamDraft(Draft):
    name: ShortText
    type: ParamType
    required: bool
    description: ShortText


class ReportItemFieldDraft(Draft):
    name: ShortText
    type: ItemFieldType
    description: ShortText


class ReportFieldDraft(Draft):
    name: ShortText
    type: ReportFieldType
    description: ShortText
    item_fields: Annotated[list[ReportItemFieldDraft], Field(max_length=8)]


class ReportDraft(Draft):
    name: ShortText
    description: LongText
    params: Annotated[list[ReportParamDraft], Field(max_length=4)]
    fields: Annotated[list[ReportFieldDraft], Field(min_length=1, max_length=10)]


class ReportsDraft(Draft):
    reports: Annotated[list[ReportDraft], Field(max_length=6)]


class WidgetDraft(Draft):
    kind: WidgetKind
    title: ShortText
    source: ShortText
    description: ShortText


class PageDraft(Draft):
    name: ShortText
    route: Annotated[str, Field(min_length=1, max_length=80)]
    title: ShortText
    purpose: LongText
    widgets: Annotated[list[WidgetDraft], Field(min_length=1, max_length=8)]


class DecisionDraft(Draft):
    title: ShortText
    decision: LongText
    rationale: LongText


class InterfaceDraft(Draft):
    overview: LongText
    currency: str | None
    pages: Annotated[list[PageDraft], Field(min_length=1, max_length=8)]
    decisions: Annotated[list[DecisionDraft], Field(min_length=1, max_length=6)]
    risks: Annotated[list[ShortText], Field(max_length=6)]


# --------------------------------------------------------------------------------------------------
# Canonical blueprint
# --------------------------------------------------------------------------------------------------


class EntityField(BaseModel):
    name: str
    type: FieldType
    required: bool
    unique: bool = False
    description: str
    enum_values: list[str] = []
    references: str | None = None
    """Name of the referenced entity (``Category``)."""
    minimum: float | None = None
    maximum: float | None = None
    max_length: int | None = None

    @property
    def label(self) -> str:
        return naming.humanize(self.name)


class Filter(BaseModel):
    field: str
    match: Match

    @property
    def label(self) -> str:
        """Label of the control that sets this filter."""
        text = naming.humanize(self.field)
        return text if self.match is Match.EQUALS else f"{text} {self.match.value}"

    @property
    def param(self) -> str:
        if self.match in {Match.FROM, Match.TO}:
            return f"{self.field}_{self.match.value}"
        if self.match is Match.CONTAINS:
            return f"{self.field}_contains"
        return self.field


class Entity(BaseModel):
    name: str
    description: str
    fields: list[EntityField]
    unique_together: list[str] = []
    operations: list[Operation]
    filters: list[Filter] = []

    @property
    def singular(self) -> str:
        return naming.to_snake(self.name)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def resource(self) -> str:
        """Name of the collection. It is stored too, for who reads the design without this code."""
        return naming.plural_snake(self.name)

    @property
    def label(self) -> str:
        return naming.humanize(self.name)

    @property
    def label_plural(self) -> str:
        return naming.humanize(self.resource)

    @property
    def path(self) -> str:
        return f"/api/{naming.to_kebab(self.resource)}"

    @property
    def id_param(self) -> str:
        return f"{self.singular}_id"

    @property
    def display_field(self) -> EntityField | None:
        """Field that identifies a record to a person, used by selects and tables."""
        strings = [f for f in self.fields if f.type is FieldType.STRING]
        preferred = [f for f in strings if f.name in {"name", "title", "label"}]
        return next(iter(preferred or strings), None)

    @property
    def date_field(self) -> EntityField | None:
        """Lists show the most recent record first when records happen on a date."""
        dated = {FieldType.DATE, FieldType.DATETIME}
        return next((f for f in self.fields if f.type in dated and f.required), None)

    @property
    def references(self) -> list[EntityField]:
        return [f for f in self.fields if f.type is FieldType.REFERENCE]

    def field(self, name: str) -> EntityField | None:
        return next((f for f in self.fields if f.name == name), None)

    def supports(self, operation: Operation) -> bool:
        return operation in self.operations

    @property
    def supports_create(self) -> bool:
        return self.supports(Operation.CREATE)

    @property
    def supports_update(self) -> bool:
        return self.supports(Operation.UPDATE)

    @property
    def supports_delete(self) -> bool:
        return self.supports(Operation.DELETE)


class ReportParam(BaseModel):
    name: str
    type: ParamType
    required: bool
    description: str


class ReportItemField(BaseModel):
    name: str
    type: ItemFieldType
    description: str


class ReportField(BaseModel):
    name: str
    type: ReportFieldType
    description: str
    item_fields: list[ReportItemField] = []


class Report(BaseModel):
    name: str
    description: str
    params: list[ReportParam] = []
    fields: list[ReportField]

    @property
    def path(self) -> str:
        return f"/api/reports/{naming.to_kebab(self.name)}"

    @property
    def schema_name(self) -> str:
        return naming.to_pascal(self.name)

    @property
    def label(self) -> str:
        return naming.humanize(self.name)

    def item_schema_name(self, field: ReportField) -> str:
        return f"{self.schema_name}{naming.to_pascal(naming.singular_snake(field.name))}"


class Widget(BaseModel):
    kind: WidgetKind
    title: str
    source: str
    """Resource name (``transactions``) or report name (``monthly_summary``)."""
    description: str


class Page(BaseModel):
    name: str
    route: str
    title: str
    purpose: str
    widgets: list[Widget]

    @property
    def component(self) -> str:
        return f"{self.name}Page"

    @property
    def managed_resource(self) -> str | None:
        """Resource this page creates and edits, if any."""
        return next((w.source for w in self.widgets if w.kind is WidgetKind.FORM), None)

    @property
    def sources(self) -> list[str]:
        return list(dict.fromkeys(w.source for w in self.widgets))


class Decision(BaseModel):
    title: str
    decision: str
    rationale: str


class EndpointParam(BaseModel):
    name: str
    type: str
    required: bool
    description: str


EndpointKind = Literal["list", "create", "retrieve", "update", "delete", "report"]


class Endpoint(BaseModel):
    method: Literal["GET", "POST", "PUT", "DELETE"]
    path: str
    operation: str
    summary: str
    kind: EndpointKind
    source: str
    params: list[EndpointParam] = []
    request_schema: str | None = None
    response_schema: str | None = None
    status: int = 200


class Blueprint(BaseModel):
    """Everything the generators and the developer agents need to know."""

    app_name: str
    slug: str
    summary: str
    overview: str = ""
    currency: str | None = None
    """ISO 4217 code used to write amounts of money, if the application handles any."""
    entities: list[Entity]
    reports: list[Report] = []
    pages: list[Page] = []
    decisions: list[Decision] = []
    risks: list[str] = []

    def entity(self, name_or_resource: str) -> Entity | None:
        return next(
            (e for e in self.entities if name_or_resource in {e.name, e.resource, e.singular}), None
        )

    def report(self, name: str) -> Report | None:
        return next((r for r in self.reports if r.name == name), None)

    def page_for(self, resource: str) -> Page | None:
        return next((p for p in self.pages if p.managed_resource == resource), None)

    @cached_property
    def creation_order(self) -> list[Entity]:
        """Entities sorted so that every reference points to one that comes earlier."""
        remaining = list(self.entities)
        ordered: list[Entity] = []
        while remaining:
            placed = {e.name for e in ordered}
            ready = [e for e in remaining if {f.references for f in e.references} <= placed]
            if not ready:
                msg = "Circular references between entities"
                raise ValueError(msg)
            ordered.extend(ready)
            remaining = [e for e in remaining if e not in ready]
        return ordered

    def referencing(self, entity: Entity) -> list[tuple[Entity, EntityField]]:
        """Entities that point to ``entity`` and the field they use."""
        return [(e, f) for e in self.entities for f in e.references if f.references == entity.name]

    @cached_property
    def endpoints(self) -> list[Endpoint]:
        result: list[Endpoint] = []
        for entity in self.entities:
            result.extend(_entity_endpoints(entity))
        result.extend(
            Endpoint(
                method="GET",
                path=report.path,
                operation=f"get_{report.name}",
                summary=report.description,
                kind="report",
                source=report.name,
                params=[EndpointParam(**p.model_dump()) for p in report.params],
                response_schema=report.schema_name,
            )
            for report in self.reports
        )
        return result


def _entity_endpoints(entity: Entity) -> list[Endpoint]:
    item_path = f"{entity.path}/{{{entity.id_param}}}"
    read = f"{entity.name}Read"
    lower = entity.label.lower()
    one = naming.with_article(lower)
    endpoints = [
        Endpoint(
            method="GET",
            path=entity.path,
            operation=f"list_{entity.resource}",
            summary=f"List {entity.label_plural.lower()}",
            kind="list",
            source=entity.resource,
            params=[_filter_param(entity, item) for item in entity.filters],
            response_schema=read,
        ),
        Endpoint(
            method="GET",
            path=item_path,
            operation=f"get_{entity.singular}",
            summary=f"Get one {lower}",
            kind="retrieve",
            source=entity.resource,
            response_schema=read,
        ),
    ]
    if entity.supports(Operation.CREATE):
        endpoints.append(
            Endpoint(
                method="POST",
                path=entity.path,
                operation=f"create_{entity.singular}",
                summary=f"Create {one}",
                kind="create",
                source=entity.resource,
                request_schema=f"{entity.name}Create",
                response_schema=read,
                status=201,
            )
        )
    if entity.supports(Operation.UPDATE):
        endpoints.append(
            Endpoint(
                method="PUT",
                path=item_path,
                operation=f"update_{entity.singular}",
                summary=f"Replace {one}",
                kind="update",
                source=entity.resource,
                request_schema=f"{entity.name}Update",
                response_schema=read,
            )
        )
    if entity.supports(Operation.DELETE):
        endpoints.append(
            Endpoint(
                method="DELETE",
                path=item_path,
                operation=f"delete_{entity.singular}",
                summary=f"Delete {one}",
                kind="delete",
                source=entity.resource,
                status=204,
            )
        )
    return endpoints


def _filter_param(entity: Entity, item: Filter) -> EndpointParam:
    field = entity.field(item.field)
    field_type = field.type if field else FieldType.STRING
    descriptions = {
        Match.EQUALS: f"Only {entity.label_plural.lower()} with this {naming.humanize(item.field)}",
        Match.FROM: f"{naming.humanize(item.field)} on or after this value",
        Match.TO: f"{naming.humanize(item.field)} on or before this value",
        Match.CONTAINS: f"{naming.humanize(item.field)} contains this text",
    }
    return EndpointParam(
        name=item.param,
        type="integer" if field_type is FieldType.REFERENCE else field_type.value,
        required=False,
        description=descriptions[item.match],
    )


# --------------------------------------------------------------------------------------------------
# Drafts -> blueprint
# --------------------------------------------------------------------------------------------------


class Review:
    """Outcome of checking a draft.

    ``issues`` are problems only the author can solve and go back to the agent; ``notes`` are
    harmless details the platform normalised, kept so the run's history explains the difference.
    """

    def __init__(self) -> None:
        self.issues: list[str] = []
        self.notes: list[str] = []

    @property
    def ok(self) -> bool:
        return not self.issues


def _without_copies[T: Draft](items: list[T], what: str, review: Review) -> list[T]:
    """A small model sometimes writes the same thing again and again, word for word."""
    kept: list[T] = []
    for item in items:
        if item not in kept:
            kept.append(item)
    if len(kept) < len(items):
        review.notes.append(f"Left out {what} written more than once with the same words.")
    return kept


def build_entities(draft: DataModelDraft, review: Review) -> list[Entity]:
    names = {naming.to_pascal(naming.singular_snake(e.name)) for e in draft.entities}
    entities: list[Entity] = []
    for item in _without_copies(draft.entities, "entities", review):
        name = naming.to_pascal(naming.singular_snake(item.name))
        entity = Entity(
            name=name,
            description=item.description,
            fields=_build_fields(name, item, names, review),
            operations=_operations(name, item.operations, review),
        )
        if entity.resource in _RESERVED_RESOURCES or keyword.iskeyword(entity.singular):
            review.issues.append(f"Entity '{name}' uses a reserved name; choose another one.")
        known = {f.name for f in entity.fields}
        entity.unique_together = _unique_together(name, item.unique_together, known, review)
        entity.filters = _build_filters(entity, item.filters, review)
        entities.append(entity)

    for duplicated in _duplicates(e.name for e in entities):
        review.issues.append(f"Entity '{duplicated}' is defined more than once.")
    _check_worth_storing(entities, review)
    _check_reference_cycles(entities, review)
    return entities


def _operations(entity: str, operations: list[Operation], review: Review) -> list[Operation]:
    unique = [op for op in Operation if op in operations]
    if Operation.CREATE not in unique:
        review.notes.append(
            f"{entity}: added the 'create' operation; without it no record could ever exist."
        )
        unique.insert(0, Operation.CREATE)
    return unique


def _build_fields(
    entity: str, draft: EntityDraft, entity_names: set[str], review: Review
) -> list[EntityField]:
    fields: list[EntityField] = []
    for item in draft.fields:
        name = naming.to_snake(item.name)
        if name in _SYSTEM_FIELDS or name == f"{naming.to_snake(entity)}_id":
            review.notes.append(f"{entity}.{name} removed: the platform manages it.")
            continue
        field = _build_field(entity, name, item, entity_names, review)
        if field is not None:
            fields.append(field)
    if not fields:
        review.issues.append(f"Entity '{entity}' has no fields of its own.")
    elif not any(f.required for f in fields):
        review.issues.append(f"Entity '{entity}' needs at least one required field.")
    for duplicated in _duplicates(f.name for f in fields):
        review.issues.append(f"Field '{entity}.{duplicated}' is defined more than once.")
    return fields


def _build_field(
    entity: str, name: str, item: FieldDraft, entity_names: set[str], review: Review
) -> EntityField | None:
    where = f"{entity}.{name}"
    field_type = item.type
    target = naming.to_pascal(naming.singular_snake(item.references)) if item.references else None

    if field_type is not FieldType.REFERENCE and name.endswith("_id"):
        implied = naming.to_pascal(name.removesuffix("_id"))
        if implied in entity_names:
            review.notes.append(f"{where} treated as a reference to {implied}.")
            field_type, target = FieldType.REFERENCE, implied

    if field_type is FieldType.REFERENCE:
        if target is None or target not in entity_names:
            review.issues.append(
                f"{where} is a reference but 'references' is {item.references!r}; it must be one "
                f"of the entities: {', '.join(sorted(entity_names))}."
            )
            return None
        if target == entity:
            review.issues.append(f"{where} references its own entity, which is not supported.")
            return None
        if not name.endswith("_id"):
            review.notes.append(f"{where} renamed to {name}_id: references end in _id.")
            name = f"{name}_id"

    if not naming.is_identifier(name) or keyword.iskeyword(name) or name in _RESERVED_FIELDS:
        review.issues.append(f"{where} is not a usable field name.")
        return None

    values = [naming.to_snake(v) for v in item.enum_values] if field_type is FieldType.ENUM else []
    if field_type is FieldType.ENUM and len(set(values)) < 2:
        review.issues.append(f"{where} is an enum and needs at least two different enum_values.")
        return None
    if field_type is FieldType.ENUM and item.unique:
        review.issues.append(
            f"{where} is an enum and also unique, so people could only create one record for each "
            "option. Use a string so that they write their own, or remove 'unique'."
        )
        return None

    minimum, maximum = _bounds(where, field_type, item, review)
    return EntityField(
        name=name,
        type=field_type,
        required=item.required,
        unique=item.unique and field_type is not FieldType.BOOLEAN,
        description=item.description,
        enum_values=list(dict.fromkeys(values)),
        references=target if field_type is FieldType.REFERENCE else None,
        minimum=minimum,
        maximum=maximum,
        max_length=_max_length(field_type, item.max_length),
    )


def _bounds(
    where: str, field_type: FieldType, item: FieldDraft, review: Review
) -> tuple[float | None, float | None]:
    if field_type not in NUMERIC_TYPES:
        return None, None
    if item.minimum is not None and item.maximum is not None and item.minimum >= item.maximum:
        review.issues.append(f"{where} has a minimum that is not below its maximum.")
        return None, None
    return item.minimum, item.maximum


def _max_length(field_type: FieldType, requested: int | None) -> int | None:
    if field_type is FieldType.STRING:
        return min(max(requested or 120, 10), 255)
    if field_type is FieldType.TEXT:
        return min(max(requested or 2000, 200), 5000)
    return None


def _unique_together(entity: str, names: list[str], known: set[str], review: Review) -> list[str]:
    result: list[str] = []
    for raw in names:
        name = naming.to_snake(raw)
        match = next((n for n in (name, f"{name}_id") if n in known), None)
        if match is None:
            review.issues.append(f"{entity}.unique_together mentions unknown field '{raw}'.")
        elif match not in result:
            result.append(match)
    # A single column is what the 'unique' flag is for.
    return result if len(result) > 1 else []


def _build_filters(entity: Entity, drafts: list[FilterDraft], review: Review) -> list[Filter]:
    filters: list[Filter] = []
    for item in drafts:
        name = naming.to_snake(item.field)
        field = entity.field(name) or entity.field(f"{name}_id")
        if field is None:
            review.issues.append(f"{entity.name} filter uses unknown field '{item.field}'.")
            continue
        match = item.match
        if match in {Match.FROM, Match.TO} and field.type not in ORDERED_TYPES:
            review.notes.append(f"{entity.name}.{field.name}: range filter changed to 'equals'.")
            match = Match.EQUALS
        if match is Match.CONTAINS and field.type not in TEXT_TYPES:
            review.notes.append(f"{entity.name}.{field.name}: text filter changed to 'equals'.")
            match = Match.EQUALS
        candidate = Filter(field=field.name, match=match)
        if candidate not in filters:
            filters.append(candidate)
    return filters


def _check_worth_storing(entities: list[Entity], review: Review) -> None:
    """An entity is something people write down, not something they look at."""
    for entity in entities:
        if entity.fields and all(f.type is FieldType.MONTH for f in entity.fields):
            review.issues.append(
                f"Entity '{entity.name}' only holds a month. People do not create months, they "
                "choose one in a filter or in a report. Remove this entity, and give a field of "
                "type month to the records that belong to a month."
            )
        written = any(f.type in TEXT_TYPES for f in entity.fields)
        if _CALCULATED.fullmatch(entity.singular) and not written:
            review.issues.append(
                f"Entity '{entity.name}' is something the application works out from the other "
                "records. Remove it: the next step designs the summaries and the charts."
            )


def _check_reference_cycles(entities: list[Entity], review: Review) -> None:
    pending = {e.name: {f.references for f in e.references} for e in entities}
    while pending:
        free = [name for name, targets in pending.items() if not targets & pending.keys()]
        if not free:
            review.issues.append(
                "These entities reference each other in a circle: " + ", ".join(sorted(pending))
            )
            return
        for name in free:
            del pending[name]


def build_reports(draft: ReportsDraft, entities: list[Entity], review: Review) -> list[Report]:
    reports: list[Report] = []
    for item in _without_copies(draft.reports, "reports", review):
        name = naming.to_snake(item.name)
        entity = next((e for e in entities if name in {e.resource, e.singular}), None)
        if entity is not None and _only_lists(entity, item):
            review.notes.append(f"Report '{name}' removed: the application already lists them.")
            continue
        if entity is not None:
            review.issues.append(
                f"Report '{name}' has the same name as an entity. Listing records is already "
                "covered; a report must compute something."
            )
            continue
        if not naming.is_identifier(name) or keyword.iskeyword(name):
            review.issues.append(f"Report name '{item.name}' is not usable.")
            continue
        report = Report(
            name=name,
            description=item.description,
            params=[
                ReportParam(**{**p.model_dump(), "name": naming.to_snake(p.name)})
                for p in item.params
            ],
            fields=_build_report_fields(name, item.fields, review),
        )
        for duplicated in _duplicates(f.name for f in report.fields):
            review.issues.append(f"Report '{name}' defines '{duplicated}' more than once.")
        _check_nobody_types_an_id(report, entities, review)
        _check_figures_per_item(report, entities, review)
        _check_every_figure_has_a_value(report, review)
        reports.append(report)
    for duplicated in _duplicates(r.name for r in reports):
        review.issues.append(f"Report '{duplicated}' is defined more than once.")
    return reports


def _only_lists(entity: Entity, report: ReportDraft) -> bool:
    """Whether a report repeats the table that every resource has, without any figure."""
    own = {"id", *(field.name for field in entity.fields)}
    columns = [naming.to_snake(i.name) for field in report.fields for i in field.item_fields]
    return all(field.item_fields for field in report.fields) and sum(
        column in own for column in columns
    ) * 2 >= len(columns)


_NO_VALUE = re.compile(r"\bnull\b|\b(?:is|are|be|as|return|returns) None\b", re.IGNORECASE)


def _check_every_figure_has_a_value(report: Report, review: Review) -> None:
    """The contract promises a value for each figure, so the text cannot promise the opposite."""
    fields = [f"{report.name}.{f.name}: {f.description}" for f in report.fields]
    items = [
        f"{report.name}.{f.name}.{item.name}: {item.description}"
        for f in report.fields
        for item in f.item_fields
    ]
    if any(_NO_VALUE.search(text) for text in (report.description, *fields, *items)):
        review.issues.append(
            f"Report '{report.name}' says that a figure can be null, but every figure always has a "
            "value. Say that it is 0, or that the item is left out of the list."
        )


def _check_nobody_types_an_id(report: Report, entities: list[Entity], review: Review) -> None:
    """The parameters of a report are typed by a person, who does not know the ids of records."""
    for entity in entities:
        names = {entity.id_param, entity.singular, f"{entity.singular}_name"}
        for param in report.params:
            if param.name in names:
                one = entity.label.lower()
                review.issues.append(
                    f"Report '{report.name}' asks for one {one} in '{param.name}'. Remove this "
                    f"parameter: people want to compare. Answer with a field of type list that "
                    f"has one item for each {one}, with its name and its figures."
                )


def _check_figures_per_item(report: Report, entities: list[Entity], review: Review) -> None:
    """A report answers with one object, so the figures of each category need a list."""
    if any(field.type == "list" for field in report.fields):
        return
    chosen = {param.name for param in report.params}
    for entity in entities:
        names = {entity.singular, f"{entity.singular}_name"}
        named = next((f.name for f in report.fields if f.name in names), None)
        if named and not any(name.startswith(entity.singular) for name in chosen):
            figures = ", ".join(f.name for f in report.fields)
            review.issues.append(
                f"Report '{report.name}' answers with one object, but '{named}' is the name of one "
                f"{entity.label.lower()} among several. Put {figures} in the item_fields of a "
                "field of type list, one item for each."
            )


def _build_report_fields(
    report: str, drafts: list[ReportFieldDraft], review: Review
) -> list[ReportField]:
    fields: list[ReportField] = []
    for item in drafts:
        name = naming.to_snake(item.name)
        if not naming.is_identifier(name) or keyword.iskeyword(name):
            review.issues.append(f"Report field '{report}.{item.name}' is not a usable name.")
            continue
        if item.type == "list" and not item.item_fields:
            review.issues.append(
                f"Report field '{report}.{name}' is a list, so item_fields must describe the "
                "fields of each item."
            )
            continue
        items = [
            ReportItemField(**{**f.model_dump(), "name": naming.to_snake(f.name)})
            for f in item.item_fields
        ]
        fields.append(
            ReportField(
                name=name,
                type=item.type,
                description=item.description,
                item_fields=items if item.type == "list" else [],
            )
        )
    return fields


_NEEDS_REPORT = frozenset(
    {
        WidgetKind.STAT,
        WidgetKind.BAR_CHART,
        WidgetKind.LINE_CHART,
        WidgetKind.DONUT_CHART,
        WidgetKind.PROGRESS,
    }
)


def build_pages(
    draft: InterfaceDraft, entities: list[Entity], reports: list[Report], review: Review
) -> list[Page]:
    pages: list[Page] = []
    for item in _without_copies(draft.pages, "pages", review):
        name = naming.to_pascal(item.name)
        if name.endswith("Page") and name != "Page":
            name = name.removesuffix("Page")
        pages.append(
            Page(
                name=name,
                route=_route(item.route, review),
                title=item.title,
                purpose=item.purpose,
                widgets=_build_widgets(name, item.widgets, entities, reports, review),
            )
        )
    for duplicated in _duplicates(p.name for p in pages):
        review.issues.append(f"Page '{duplicated}' is defined more than once.")
    for duplicated in _duplicates(p.route for p in pages):
        review.issues.append(f"Route '{duplicated}' is used by more than one page.")
    if pages and not any(p.route == "/" for p in pages):
        review.notes.append(f"{pages[0].name} is served at '/': the application needs a home page.")
        pages[0].route = "/"
    pages = _without_repeated_pages(pages, review)
    _check_page_coverage(pages, entities, reports, review)
    return pages


def _without_repeated_pages(pages: list[Page], review: Review) -> list[Page]:
    """Two pages with the same figures shown in the same way are one page with two names."""

    def shown(page: Page) -> set[tuple[WidgetKind, str]]:
        return {(widget.kind, widget.source) for widget in page.widgets}

    kept = pages
    for page in reversed(pages):
        if page.route == "/" or page.managed_resource or not page.widgets:
            continue
        others = [other for other in kept if other is not page]
        same = next((other for other in others if shown(page) <= shown(other)), None)
        if same is not None:
            review.notes.append(f"{page.name} removed: {same.name} already shows all of it.")
            kept = others
    return kept


def normalise_currency(raw: str | None, review: Review) -> str | None:
    """Keep a well-formed ISO 4217 code; anything else falls back to plain numbers."""
    code = (raw or "").strip().upper()
    if re.fullmatch(r"[A-Z]{3}", code):
        return code
    if code and code not in {"NONE", "NULL", "N/A"}:
        review.notes.append(f"Currency '{raw}' is not an ISO code; amounts are shown as numbers.")
    return None


def _route(raw: str, review: Review) -> str:
    if ":" in raw or "{" in raw:
        review.issues.append(f"Route '{raw}' has parameters; pages must have fixed routes.")
    segments = [naming.to_kebab(s) for s in raw.split("/") if naming.to_kebab(s)]
    return "/" + "/".join(segments)


def _build_widgets(
    page: str,
    drafts: list[WidgetDraft],
    entities: list[Entity],
    reports: list[Report],
    review: Review,
) -> list[Widget]:
    resources = {e.resource for e in entities}
    report_names = {r.name for r in reports}
    widgets: list[Widget] = []
    for item in drafts:
        snake = naming.to_snake(item.source)
        plural = naming.plural_snake(item.source)
        source = snake if snake in report_names else plural
        if source not in resources and source not in report_names:
            review.issues.append(
                f"Page {page}: widget '{item.title}' has source '{item.source}', which is neither "
                f"a resource ({', '.join(sorted(resources))}) nor a report "
                f"({', '.join(sorted(report_names)) or 'none'})."
            )
            continue
        if item.kind in _NEEDS_REPORT and source not in report_names:
            review.issues.append(
                f"Page {page}: '{item.kind}' widget '{item.title}' must take its data from a "
                f"report ({', '.join(sorted(report_names)) or 'none defined'}), not '{source}'."
            )
            continue
        if item.kind is WidgetKind.FILTERS and source not in resources:
            review.notes.append(
                f"{page}: '{item.title}' is not needed. Reports already have their own controls."
            )
            continue
        if item.kind is WidgetKind.FORM and source not in resources:
            review.issues.append(
                f"Page {page}: '{item.kind}' widget '{item.title}' must use a resource "
                f"({', '.join(sorted(resources))}), not '{source}'."
            )
            continue
        widgets.append(
            Widget(kind=item.kind, title=item.title, source=source, description=item.description)
        )
    return widgets


def _check_page_coverage(
    pages: list[Page], entities: list[Entity], reports: list[Report], review: Review
) -> None:
    for page in pages:
        managed = {w.source for w in page.widgets if w.kind is WidgetKind.FORM}
        if len(managed) > 1:
            review.issues.append(
                f"Page {page.name} has forms for {', '.join(sorted(managed))}. Give each resource "
                "its own page."
            )
    for entity in entities:
        homes = [p for p in pages if p.managed_resource == entity.resource]
        if not homes:
            review.issues.append(
                f"No page manages '{entity.resource}'. Add a page with a 'form' and a 'table' "
                f"widget whose source is '{entity.resource}'."
            )
            continue
        if len(homes) > 1:
            names = ", ".join(p.name for p in homes)
            review.issues.append(f"'{entity.resource}' has a form on several pages: {names}.")
        home = homes[0]
        if not any(
            w.kind is WidgetKind.TABLE and w.source == entity.resource for w in home.widgets
        ):
            review.notes.append(f"{home.name}: added the table of {entity.resource}.")
            home.widgets.append(
                Widget(
                    kind=WidgetKind.TABLE,
                    title=entity.label_plural,
                    source=entity.resource,
                    description=f"All {entity.label_plural.lower()} with row actions",
                )
            )
        if entity.filters and not any(
            w.kind is WidgetKind.FILTERS and w.source == entity.resource for w in home.widgets
        ):
            review.notes.append(f"{home.name}: added the filters of {entity.resource}.")
            home.widgets.insert(
                0,
                Widget(
                    kind=WidgetKind.FILTERS,
                    title=f"Filter {entity.label_plural.lower()}",
                    source=entity.resource,
                    description="Narrow down the table",
                ),
            )
    shown = {w.source for p in pages for w in p.widgets}
    for report in reports:
        if report.name not in shown:
            review.issues.append(
                f"Report '{report.name}' is not shown on any page. Add a widget that uses it."
            )


def _duplicates(names: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    repeated: dict[str, None] = {}
    for name in names:
        if name in seen:
            repeated[name] = None
        seen.add(name)
    return list(repeated)
