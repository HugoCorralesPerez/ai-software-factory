"""What agents need to know about the code that already exists.

These texts go into the prompts of the developers, and the derived tests rely on them. A unit test
compares them with the template, so that they cannot drift apart unnoticed.
"""

from ai_factory.domain import naming
from ai_factory.domain.blueprint import Blueprint, Entity, Report

BACKEND_CORE = """\
app.core.database: Base (declarative base of every model)
app.core.errors: NotFoundError(message) for unknown ids, InvalidDataError(message) for data that \
points to something that does not exist or breaks a business rule, ConflictError(message) for \
clashes with existing data. The database rejects duplicates and the deletion of referenced records \
by itself, and the application turns that into an answer for the user: do not check it.
app.core.types: DecimalNumber (type of decimals in schemas), Month (type of "YYYY-MM" text in \
schemas), month_range(month) -> (first day, first day of the next month), \
month_of(date) -> "YYYY-MM"."""

COLUMN_TYPES = """\
string -> Mapped[str] = mapped_column(String(<max length>))
text -> Mapped[str] = mapped_column(Text)
integer -> Mapped[int]
decimal -> Mapped[Decimal] = mapped_column(Numeric(12, 2))
boolean -> Mapped[bool]
date -> Mapped[dt.date]
datetime -> Mapped[dt.datetime]
month -> Mapped[str] = mapped_column(String(7))
enum -> Mapped[str] = mapped_column(String(40))
reference -> Mapped[int] = mapped_column(ForeignKey("<table>.id"), index=True)
Optional fields are Mapped[<type> | None]. Unique fields add unique=True. Every other field is \
required and has no default."""

SCHEMA_TYPES = """\
string, text -> str with Field(min_length=1, max_length=...) when required
integer -> int; decimal -> DecimalNumber with Field(max_digits=12, decimal_places=2)
boolean -> bool; date -> dt.date; datetime -> dt.datetime
month -> Month, which already checks by itself that the text is a month such as "2026-03"
enum -> Literal[...] with exactly the listed values; reference -> int
"at least" is Field(ge=...) and "at most" is Field(le=...).
Optional fields are `<type> | None` with None as default. Required fields have no default."""

REPORT_QUERIES = """\
- Totals without groups: one query with .one(), and no loop. When each total counts only some \
records: func.sum(Model.amount).filter(Model.kind == "x"). A function has "filter"; "where" \
belongs to select().
- With nothing to add up, SUM is None: write `total or Decimal(0)` before doing sums with it.
- One month: start, end = month_range(month), and then \
.where(Model.date >= start, Model.date < end).
- A row for each day: group by the date column as it is. For each month: group by \
func.strftime("%Y-%m", Model.date).
- A row for every category, also for those without records: select from the category, and put the \
conditions about the other table inside the join: \
.outerjoin(Model, and_(Model.category_id == Category.id, Model.date >= start, Model.date < end))."""

FORM_KIT = """\
import { ... } from "../ui" (from src/pages/ it is "../components/ui"):
- TextField { label, type?, step?, value, onChange, error?, hint? }, TextAreaField, \
SelectField { label, options: { value: string, label: string }[], placeholder? }, \
CheckboxField { label, checked, onChange }
- FormActions { submitting, error, onCancel }: Save and Cancel buttons and the error of the form"""

PAGE_KIT = """\
- PageHeader { title, description?, actions? }: heading of the page, with its main buttons
- Button { onClick, variant?: "primary" | "secondary" | "danger" | "ghost" }
- DataTable { caption, columns: { header, render: (row) => ReactNode, align?: "right" }[], rows, \
rowKey, actions?: (row) => ReactNode, empty? }
- RowActions { label, onEdit?, onDelete? }: buttons of a row; label names the record
- Dialog { title, onClose, children }: render it only while it is open
- ConfirmDialog { title, message, busy?, error?, onConfirm, onCancel }: render it only while open
- FilterBar { children }: container of the filters of a table
- StatCard { label, value: string, hint?, tone?: "neutral" | "positive" | "negative" }
- BarChart, DonutChart, LineChart { title, data: { label: string, value: number }[], format? }
- ProgressBar { label, value: number, max: number, format? }: used part of a limit
- Card { title?, children }: groups content, for example several ProgressBar
- LoadingState, ErrorState { message, onRetry? }, EmptyState { title, description?, action? }"""

FORMAT_HELPERS = """\
import { ... } from "../lib/format": formatMoney(number) for amounts of money, \
formatDecimal(number), formatInteger(number), formatDate(text | null), \
formatMonth("YYYY-MM"), humanize(enum value), today() -> "YYYY-MM-DD", currentMonth() -> "YYYY-MM"
import { errorMessage } from "../lib/http": errorMessage(error) -> text for the user"""

FORM_HELPERS = """\
import { ... } from "../../lib/form": useForm({ initial, validate, submit }) returns \
{ values, field(name), checkbox(name), handleSubmit, submitting, error }. Values are text, \
whatever the field; checkboxes are booleans.
Rules, each one returns a message or undefined: required(value, label), maxLength(value, limit, \
label), numeric(value, label), wholeNumber(value, label), atLeast(value, limit, label), \
atMost(value, limit, label). firstError(...rules) returns the first message.
import { today, currentMonth } from "../../lib/format": default values for dates and months."""


def hooks_for(blueprint: Blueprint, sources: list[str], module: str = "../api") -> str:
    """Hooks that give a component access to the resources and reports in ``sources``.

    Of the resources they refer to, only what is needed to choose and to name a record.
    """
    lines: list[str] = []
    pointed: dict[str, Entity] = {}
    for source in sources:
        entity, report = blueprint.entity(source), blueprint.report(source)
        if entity is not None:
            lines += _resource_hooks(blueprint, entity, module)
            for field in entity.references:
                target = blueprint.entity(field.references or "")
                if target is not None and target.resource not in sources:
                    pointed[target.resource] = target
        elif report is not None:
            lines += _report_hook(report, module)
    for resource, entity in pointed.items():
        lines += [f'"{module}/{resource}":', *lookup_hooks(entity)]
    return "\n".join(lines)


def _resource_hooks(blueprint: Blueprint, entity: Entity, module: str) -> list[str]:
    name, plural = entity.name, naming.to_pascal(entity.resource)
    filters = f"filters: {name}Filters" if entity.filters else ""
    lines = [
        f'"{module}/{entity.resource}":',
        f"- use{plural}({filters}): query whose data is {name}[]",
    ]
    if entity.supports_create:
        lines.append(f"- useCreate{name}(): mutation that takes a {name}Input")
    if entity.supports_update:
        lines.append(f"- useUpdate{name}(): mutation that takes {{ id, input: {name}Input }}")
    if entity.supports_delete:
        lines.append(f"- useDelete{name}(): mutation that takes the id")
    if blueprint.referencing(entity):
        lines += lookup_hooks(entity)
    return lines


def lookup_hooks(entity: Entity) -> list[str]:
    noun = entity.label.lower()
    return [
        f"- use{entity.name}Options(): options of a SelectField that chooses "
        + naming.with_article(noun),
        f"- use{entity.name}Names(): function (id: number | null) => name of the {noun}",
    ]


def _report_hook(report: Report, module: str) -> list[str]:
    parameters = f"params: {report.schema_name}Params" if report.params else ""
    return [
        f'"{module}/reports":',
        f"- use{report.schema_name}({parameters}): query whose data is {report.schema_name}",
    ]


QUERY_NOTES = """\
A query has data (undefined while loading), isPending, isError, error and refetch().
A mutation has mutate(input, { onSuccess }), mutateAsync(input), isPending, isError, error, reset().
Saving refreshes every list and report by itself."""
