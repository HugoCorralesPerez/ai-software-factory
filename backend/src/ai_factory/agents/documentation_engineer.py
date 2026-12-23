"""Documentation of the generated application.

Facts (commands, endpoints, structure, results, limits) are written by code. The model writes the
user guide, where understanding matters, and every name it uses is checked against the interface.
"""

import re
from typing import Annotated

from pydantic import Field

from ai_factory.agents.answers import ask_structured
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import Workbench, question
from ai_factory.documents.manual import Guide, GuideTask, interface_names
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.requirements import Draft, LongText, RequirementsSpec, Sentence, ShortText

ROLE = AgentRole.DOCUMENTATION_ENGINEER

_BOLD = re.compile(r"\*\*(.+?)\*\*")


class GuideTaskDraft(Draft):
    title: ShortText
    page: str
    steps: Annotated[list[Sentence], Field(min_length=1, max_length=8)]


class GuideDraft(Draft):
    introduction: LongText
    tasks: Annotated[list[GuideTaskDraft], Field(min_length=3, max_length=14)]
    good_to_know: Annotated[list[ShortText], Field(max_length=6)]


def write_guide(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    *,
    task_id: str | None = None,
) -> Guide | None:
    """The user guide, or nothing if the model never wrote one that matches the interface."""
    prompt = (
        f"Write the user guide of {blueprint.app_name}: {requirements.summary}\n\n"
        f"Its interface has this, and nothing else:\n{describe_interface(blueprint)}\n\n"
        "What people want to do with it:\n"
        + "\n".join(f"- {item.title}: {item.description}" for item in requirements.functional)
        + '\n\nExplain one task per thing people want to do. "page" is the page where the task '
        "starts. Each step is one short sentence without a number. Write the names of pages, "
        "buttons and fields in bold, exactly as they appear above, for example **New book**. Use "
        'bold for nothing else. In "good_to_know" write what surprises a new user, such as what '
        "cannot be deleted."
    )
    try:
        draft = ask_structured(
            bench.gateway,
            question(ROLE, "Write the user guide", prompt, task_id=task_id),
            GuideDraft,
            lambda answer: review_guide(blueprint, answer),
        )
    except AgentOutputError as error:
        bench.journal.event(
            "documents",
            f"The user guide was not accepted: {error}",
            level="warning",
            agent=ROLE,
            task_id=task_id,
            data={"issues": error.issues[:10]},
        )
        return None
    guide = usable_part(blueprint, draft)
    if left_out := len(draft.tasks) - len(guide.tasks):
        bench.journal.event(
            "documents",
            f"{left_out} explanations of the guide were left out, because they name things that "
            "the application does not have",
            agent=ROLE,
            task_id=task_id,
        )
    return guide


def describe_interface(blueprint: Blueprint) -> str:
    lines = []
    for page in blueprint.pages:
        lines.append(f"Page **{page.title}**: {page.purpose}")
        entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
        lines += [f"  - {w.title}: {w.description}" for w in page.widgets if w.kind != "form"]
        if entity is None:
            continue
        fields = ", ".join(f"**{f.label}**" for f in entity.fields)
        lines.append(f"  - Button **New {entity.label.lower()}** opens a form with: {fields}.")
        lines.append("  - The form has the buttons **Save** and **Cancel**.")
        if entity.supports_update:
            lines.append("  - Each row has the button **Edit**.")
        if entity.supports_delete:
            lines.append("  - Each row has the button **Delete**, which asks for confirmation.")
        if entity.filters:
            filters = ", ".join(f"**{item.label}**" for item in entity.filters)
            lines.append(f"  - Filters: {filters}.")
    return "\n".join(lines)


def usable_part(blueprint: Blueprint, draft: GuideDraft) -> Guide:
    """The guide without the explanations that name something that is not on the screen."""
    pages = {page.title.lower(): page.title for page in blueprint.pages}
    known = {name.lower() for name in interface_names(blueprint)}
    return Guide(
        introduction=draft.introduction,
        tasks=[
            GuideTask(task.title, page, list(task.steps))
            for task in draft.tasks
            if (page := pages.get(_plain(task.page).removesuffix(" page")))
            and not _invented([task.title, *task.steps], known)
        ],
        good_to_know=[text for text in draft.good_to_know if not _invented([text], known)],
    )


def review_guide(blueprint: Blueprint, draft: GuideDraft) -> list[str]:
    """It is good if what can be used of it explains every page."""
    known = {name.lower() for name in interface_names(blueprint)}
    explained = {task.page for task in usable_part(blueprint, draft).tasks}
    titles = [page.title for page in blueprint.pages]
    missing = [title for title in titles if title not in explained]
    if not missing and not _invented([draft.introduction], known):
        return []
    texts = [draft.introduction, *(text for t in draft.tasks for text in (t.title, *t.steps))]
    return [
        *(
            f"**{name}** is not a page, button or field of the application."
            for name in _invented(texts, known)
        ),
        *(
            f"No task explains the page '{title}'. The pages are: {', '.join(titles)}."
            for title in missing
        ),
    ]


def _invented(texts: list[str], known: set[str]) -> list[str]:
    """Names in bold that nobody will find on the screen."""
    names = dict.fromkeys(name for text in texts for name in _BOLD.findall(text))
    return [name for name in names if _plain(name) not in known]


def _plain(name: str) -> str:
    return name.replace("*", "").strip(" .,:;\"'").lower()
