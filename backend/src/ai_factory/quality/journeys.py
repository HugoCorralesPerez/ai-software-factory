"""What a person does with the finished application, from the menu to the last deletion.

The journeys are derived from the blueprint, like every other contract test, so they existed before
the pages did. They use the real server and a real database: nothing here is simulated.
"""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx2

from ai_factory.domain import naming
from ai_factory.domain.blueprint import (
    NUMERIC_TYPES,
    TEXT_TYPES,
    Blueprint,
    Entity,
    EntityField,
    FieldType,
    Filter,
    Match,
    Page,
    WidgetKind,
)
from ai_factory.generator import samples
from ai_factory.generator.units import form_unit, page_unit
from ai_factory.quality.browser import DESKTOP, PHONE, Visitor
from ai_factory.quality.running import RunningApplication

_DATA_WIDGETS = frozenset(WidgetKind) - {WidgetKind.FORM, WidgetKind.FILTERS}


@dataclass
class Scene:
    """Where a journey happens: an application with an empty database, and somebody using it."""

    blueprint: Blueprint
    app: RunningApplication
    visitor: Visitor
    stored: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @property
    def client(self) -> httpx2.Client:
        return self.app.client

    def store(self, entity: Entity, **changes: samples.Json) -> dict[str, Any]:
        """Add a record through the API, and first the records it refers to."""
        number = len(self.stored.get(entity.resource, [])) + 1
        payload = {**self.values(entity, number), **changes}
        response = self.client.post(entity.path, json=payload)
        if response.status_code != 201:
            raise AssertionError(
                f"The data could not be prepared: POST {entity.path} answered "
                f"{response.status_code} to {payload}"
            )
        record: dict[str, Any] = response.json()
        self.stored.setdefault(entity.resource, []).append(record)
        return record

    def values(self, entity: Entity, number: int = 1) -> dict[str, samples.Json]:
        """Valid values for a record of today, so that pages about the current month show it."""
        values = {item.name: value_today(item, number) for item in entity.fields}
        for item in entity.references:
            target = self.blueprint.entity(item.references or "")
            if target is not None:
                known = self.stored.get(target.resource) or [self.store(target)]
                values[item.name] = known[0]["id"]
        return values

    def fetch(self, entity: Entity) -> list[dict[str, Any]]:
        """What the application has really stored."""
        records: list[dict[str, Any]] = self.client.get(entity.path).json()
        return records


@dataclass(frozen=True)
class Journey:
    name: str
    files: tuple[str, ...]
    """Files behind it, the most likely culprit first."""
    walk: Callable[[Scene], None]
    proves: str = ""
    """Beginning of the names of the component tests that check the same with a simulated API."""
    phone: bool = False
    picture: str = ""

    @property
    def identity(self) -> str:
        return f"{self.files[0]}::{self.name}"

    @property
    def viewport(self) -> Any:
        return PHONE if self.phone else DESKTOP


def value_today(item: EntityField, number: int) -> samples.Json:
    today = dt.datetime.now().astimezone().date().isoformat()
    if item.type is FieldType.DATE:
        return today
    if item.type is FieldType.DATETIME:
        return f"{today}T10:30:00"
    if item.type is FieldType.MONTH:
        return today[:7]
    return samples.sample(item, number)


def journeys(blueprint: Blueprint) -> list[Journey]:
    result: list[Journey] = []
    for page in blueprint.pages:
        result += _page_journeys(page)
        entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
        if entity is not None:
            result += _resource_journeys(blueprint, page, entity)
    if len(blueprint.pages) > 1:
        first, second = blueprint.pages[:2]
        result.append(
            Journey(
                "The interface says so when the server stops answering",
                (page_unit(second).path,),
                lambda scene: _server_stops(scene, first, second),
            )
        )
    return result


# Any page -----------------------------------------------------------------------------------------


def _page_journeys(page: Page) -> list[Journey]:
    files = (page_unit(page).path,)
    name = naming.to_kebab(page.name)
    return [
        Journey(
            f"{page.title}: opens from the menu before there is any data",
            files,
            lambda scene: _open_empty(scene, page),
        ),
        Journey(
            f"{page.title}: shows the stored data",
            files,
            lambda scene: _show_data(scene, page),
            proves="shows ",
            picture=name,
        ),
        Journey(
            f"{page.title}: fits the screen of a phone",
            files,
            lambda scene: _fit_phone(scene, page),
            phone=True,
            picture=f"{name}-phone",
        ),
    ]


def _open_empty(scene: Scene, page: Page) -> None:
    visitor = scene.visitor
    visitor.page.goto("/")
    visitor.follow(page.title)
    visitor.expect_no_alert("Without any data")
    visitor.expect_no_sideways_scroll()


def _show_data(scene: Scene, page: Page) -> None:
    _store_everything(scene)
    visitor = scene.visitor
    visitor.open(page.route, page.title)
    visitor.expect_no_alert("With data stored")
    answers = _report_answers(scene)
    for widget in page.widgets:
        if widget.kind not in _DATA_WIDGETS:
            continue
        entity = scene.blueprint.entity(widget.source)
        if entity is not None:
            _expect_record_shown(scene, entity, widget.title)
        elif widget.source not in answers:
            raise AssertionError(f"'{widget.title}' never asked the API for its data")
        elif widget.kind is WidgetKind.STAT:
            _expect_figure(visitor, answers[widget.source], widget.title)
        else:
            _expect_names(visitor, answers[widget.source], widget.title)


def _report_answers(scene: Scene) -> dict[str, Any]:
    """What the API answered to the page, by report."""
    names = {report.path: report.name for report in scene.blueprint.reports}
    answers = {}
    for request in scene.visitor.requests:
        name = names.get(httpx2.URL(request.url).path)
        response = request.response() if name else None
        if name and response is not None and response.ok:
            answers[name] = response.json()
    return answers


def _store_everything(scene: Scene) -> None:
    """A record of each kind, and one more for every other option it can have."""
    for entity in scene.blueprint.creation_order:
        first = scene.stored.get(entity.resource) or [scene.store(entity)]
        choice = next((f for f in entity.fields if f.type is FieldType.ENUM), None)
        if choice is None or not first:
            continue
        for number, option in enumerate(choice.enum_values[1:], start=2):
            changes: dict[str, samples.Json] = {choice.name: option}
            for item in entity.fields:
                if item.type in NUMERIC_TYPES:
                    # Different amounts, so that they do not cancel each other out.
                    changes[item.name] = samples.number_pair(item)[number % 2]
            scene.store(entity, **changes)


def _expect_record_shown(scene: Scene, entity: Entity, title: str) -> None:
    shown = entity.display_field
    if shown is not None:
        text = str(scene.stored[entity.resource][0][shown.name])
        scene.visitor.expect_text(text, f"In '{title}'")


def _expect_names(visitor: Visitor, answer: dict[str, Any], title: str) -> None:
    """The names inside the lists of a report are what makes a chart understandable."""
    lists = [value for value in answer.values() if isinstance(value, list)]
    names = {
        value
        for items in lists
        for item in items
        for value in item.values()
        if isinstance(value, str) and value.strip() and not _looks_like_a_date(value)
    }
    for name in sorted(names):
        visitor.expect_text(name, f"In '{title}'")


def _expect_figure(visitor: Visitor, answer: dict[str, Any], title: str) -> None:
    figures = [
        value
        for value in answer.values()
        if isinstance(value, int | float) and not isinstance(value, bool) and value
    ]
    if not figures:
        return
    text = visitor.page.get_by_role("main").text_content() or ""
    if not any(written in text for figure in figures for written in _written(figure)):
        listed = ", ".join(f"{figure:,}" for figure in figures)
        raise AssertionError(f"'{title}' shows none of the figures of its report ({listed})")


def _written(figure: float) -> set[str]:
    """Ways in which a page may write a number."""
    value = abs(figure)
    return {f"{value:,.2f}", f"{value:,.1f}", f"{value:,.0f}", f"{value:.2f}", f"{value:g}"}


def _looks_like_a_date(value: str) -> bool:
    return len(value) >= 7 and value[:4].isdigit() and value[4] == "-"


def _fit_phone(scene: Scene, page: Page) -> None:
    _store_everything(scene)
    scene.visitor.open(page.route, page.title)
    scene.visitor.expect_no_sideways_scroll()
    entity = scene.blueprint.entity(page.managed_resource or "")
    if entity is not None and entity.supports_create:
        title = f"New {entity.label.lower()}"
        scene.visitor.press(title)
        scene.visitor.dialog(title)
        scene.visitor.expect_no_sideways_scroll()
        scene.visitor.press("Cancel", inside=scene.visitor.dialog(title))


def _server_stops(scene: Scene, first: Page, second: Page) -> None:
    visitor = scene.visitor
    visitor.open(first.route, first.title)
    scene.app.stop()
    visitor.follow(second.title)
    visitor.expect_alert("With the server stopped")


# Pages that manage records ------------------------------------------------------------------------


def _resource_journeys(blueprint: Blueprint, page: Page, entity: Entity) -> list[Journey]:
    form, own = form_unit(entity).path, page_unit(page).path
    one = naming.with_article(entity.label.lower())
    many = entity.label_plural.lower()
    result: list[Journey] = []

    def add(name: str, walk: Callable[[Scene, Page, Entity], None], proves: str = "") -> None:
        files = (form, own) if walk in {_create, _reject_empty, _edit} else (own,)
        name = f"{page.title}: {name}"
        result.append(Journey(name, files, lambda scene: walk(scene, page, entity), proves))

    if entity.supports_create:
        add(f"{one} is created and still there after a reload", _create, "creates ")
        if _typed_required_field(entity) is not None:
            add(f"{one} without its data is not accepted", _reject_empty, "does not send ")
    if entity.supports_create and entity.supports_update and _changeable(entity) is not None:
        add(f"{one} is edited without losing its other data", _edit, "edits ")
    if entity.supports_create and entity.supports_delete:
        add(f"{one} is deleted after confirming it", _delete, "asks before deleting ")
        if blueprint.referencing(entity):
            add(f"{one} in use is not deleted, and the page says why", _keep_used)
    has_filters = any(
        w.kind is WidgetKind.FILTERS and w.source == entity.resource for w in page.widgets
    )
    if has_filters and entity.filters and entity.supports_create and _has_row_buttons(entity):
        add(f"the filters choose the right {many}", _filter, "filters ")
    return result


def _has_row_buttons(entity: Entity) -> bool:
    return entity.supports_update or entity.supports_delete


def form_text(item: EntityField, value: samples.Json) -> str | bool:
    """How a person writes a value in its control."""
    if isinstance(value, bool):
        return value
    if item.type is FieldType.DATETIME:
        return str(value)[:16]
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _same(item: EntityField, stored: object, wanted: object) -> bool:
    if item.type is FieldType.DATETIME:
        return str(stored)[:16] == str(wanted)[:16]
    return stored == wanted


def _expect_stored(entity: Entity, records: list[dict[str, Any]], wanted: dict[str, Any]) -> None:
    if len(records) != 1:
        raise AssertionError(f"The API has {len(records)} records instead of 1")
    for item in entity.fields:
        stored = records[0].get(item.name)
        if not _same(item, stored, wanted[item.name]):
            raise AssertionError(
                f"'{item.label}' was stored as {stored!r} instead of {wanted[item.name]!r}"
            )


def _create(scene: Scene, page: Page, entity: Entity) -> None:
    visitor = scene.visitor
    wanted = scene.values(entity)
    title = f"New {entity.label.lower()}"
    visitor.open(page.route, page.title)
    visitor.press(title)
    dialog = visitor.dialog(title)
    for item in entity.fields:
        visitor.fill(dialog, item.label, form_text(item, wanted[item.name]))
    visitor.press("Save", inside=dialog)
    visitor.expect_closed(dialog, title)
    _expect_stored(entity, scene.fetch(entity), wanted)
    if _has_row_buttons(entity):
        visitor.expect_records(1, "After saving")
        visitor.reload()
        visitor.expect_records(1, "After loading the page again")


def _typed_required_field(entity: Entity) -> EntityField | None:
    typed = TEXT_TYPES | NUMERIC_TYPES
    return next((f for f in entity.fields if f.required and f.type in typed), None)


def _reject_empty(scene: Scene, page: Page, entity: Entity) -> None:
    visitor = scene.visitor
    item = _typed_required_field(entity)
    if item is None:
        return
    title = f"New {entity.label.lower()}"
    for reference in entity.references:
        target = scene.blueprint.entity(reference.references or "")
        if target is not None:
            scene.store(target)
    visitor.open(page.route, page.title)
    visitor.press(title)
    dialog = visitor.dialog(title)
    visitor.fill(dialog, item.label, "")
    visitor.press("Save", inside=dialog)
    visitor.expect_invalid(dialog, item.label)
    if scene.fetch(entity):
        raise AssertionError("A record without its required data was stored")


def _changeable(entity: Entity) -> tuple[EntityField, samples.Json] | None:
    """A field and another valid value for it."""
    shown = entity.display_field
    if shown is not None:
        return shown, samples.sample(shown, 7)
    for item in entity.fields:
        if item.type in NUMERIC_TYPES:
            return item, samples.number_pair(item)[1]
        if item.type is FieldType.ENUM and len(item.enum_values) > 1:
            return item, item.enum_values[1]
    return None


def _edit(scene: Scene, page: Page, entity: Entity) -> None:
    change = _changeable(entity)
    if change is None:
        return
    item, value = change
    visitor = scene.visitor
    original = scene.store(entity)
    title = f"Edit {entity.label.lower()}"
    visitor.open(page.route, page.title)
    _press_in_row(visitor, "Edit")
    dialog = visitor.dialog(title)
    visitor.fill(dialog, item.label, form_text(item, value))
    visitor.press("Save", inside=dialog)
    visitor.expect_closed(dialog, title)
    _expect_stored(entity, scene.fetch(entity), {**original, item.name: value})
    if item.type in TEXT_TYPES:
        visitor.expect_text(str(value), "After saving the change")


def _delete(scene: Scene, page: Page, entity: Entity) -> None:
    visitor = scene.visitor
    scene.store(entity)
    title = f"Delete {entity.label.lower()}"
    visitor.open(page.route, page.title)
    _press_in_row(visitor, "Delete")
    dialog = visitor.dialog(title)
    if len(scene.fetch(entity)) != 1:
        raise AssertionError("It was deleted before anybody confirmed it")
    visitor.press("Delete", inside=dialog)
    visitor.expect_closed(dialog, title)
    visitor.expect_records(0, "After deleting")
    if scene.fetch(entity):
        raise AssertionError("The API still has the deleted record")


def _keep_used(scene: Scene, page: Page, entity: Entity) -> None:
    visitor = scene.visitor
    user = scene.blueprint.referencing(entity)[0][0]
    scene.store(user)
    answer = scene.client.delete(f"{entity.path}/{scene.stored[entity.resource][0]['id']}")
    if answer.status_code != 409:
        raise AssertionError(f"The API answered {answer.status_code} instead of 409")
    visitor.open(page.route, page.title)
    _press_in_row(visitor, "Delete")
    dialog = visitor.dialog(f"Delete {entity.label.lower()}")
    visitor.press("Delete", inside=dialog)
    visitor.expect_alert("After trying to delete it", answer.json()["detail"])


def _press_in_row(visitor: Visitor, action: str) -> None:
    visitor.expect_records(1, "With one record stored")
    names = visitor.records().first.get_by_role("button").all()
    for button in names:
        name = button.get_attribute("aria-label") or button.inner_text()
        if name.startswith(f"{action} "):
            button.click()
            return
    raise AssertionError(f"The record has no button '{action} ...'")


def _filter(scene: Scene, page: Page, entity: Entity) -> None:
    visitor = scene.visitor
    record = scene.store(entity)
    chosen = [(item, *_filter_values(scene, entity, item, record)) for item in entity.filters]
    visitor.open(page.route, page.title)
    bar = visitor.page.get_by_role("search", name="Filters")
    for item, other, own in chosen:
        if other is not None:
            visitor.fill(bar, item.label, other)
            visitor.expect_records(0, f"With the filter '{item.label}' set to another value")
        visitor.fill(bar, item.label, own)
        visitor.expect_records(1, f"With the filter '{item.label}' set to the value of the record")
        visitor.fill(bar, item.label, False if isinstance(own, bool) else "")
        visitor.expect_records(1, f"After clearing the filter '{item.label}'")


def _filter_values(
    scene: Scene, entity: Entity, item: Filter, record: dict[str, Any]
) -> tuple[str | None, str | bool]:
    """A value that leaves the only record out, if there is one, and a value that keeps it."""
    target = entity.field(item.field)
    if target is None:
        raise ValueError(f"{entity.name} has no field {item.field}")
    own = record[item.field]
    if item.match is Match.CONTAINS:
        return "nothing like this", str(own)[1:].strip()
    other: str | None = None
    if target.type in TEXT_TYPES:
        other = "nothing like this"
    elif target.type is FieldType.REFERENCE:
        referred = scene.blueprint.entity(target.references or "")
        other = str(scene.store(referred)["id"]) if referred else None
    elif target.type is FieldType.ENUM:
        other = next((option for option in target.enum_values if option != own), None)
    else:
        other = _moved(target, own, -1 if item.match is Match.TO else 1)
    return other, form_text(target, own)


def _moved(item: EntityField, value: Any, step: int) -> str | None:
    """The next or the previous value of an ordered field."""
    if item.type in NUMERIC_TYPES:
        return str(form_text(item, value + step))
    if item.type is FieldType.DATE:
        return (dt.date.fromisoformat(value) + dt.timedelta(days=step)).isoformat()
    if item.type is FieldType.DATETIME:
        moment = dt.datetime.fromisoformat(value) + dt.timedelta(days=step)
        return moment.strftime("%Y-%m-%dT%H:%M")
    if item.type is FieldType.MONTH:
        year, month = (int(part) for part in value.split("-"))
        index = year * 12 + month - 1 + step
        return f"{index // 12:04d}-{index % 12 + 1:02d}"
    return None
