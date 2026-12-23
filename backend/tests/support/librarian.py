"""A model that knows the reference application by heart.

It answers every question the agents ask while they build it, so a whole run can be tested with
real files, tools, tests and browser, and a script in the only place where a model would be.
"""

import json
import re
from collections.abc import Callable

from ai_factory.agents import architect, planner, qa_engineer
from ai_factory.documents import manual
from ai_factory.llm.base import CompletionRequest
from ai_factory.quality.scenarios import AcceptanceDraft
from tests.support import library
from tests.support.requirements import PRODUCT, QUALITY

BLUEPRINT = library.load_blueprint()
type CodeWriter = Callable[[str, int], str]


class Librarian:
    def __init__(self, write: CodeWriter | None = None) -> None:
        self.write = write or (lambda path, _: library.reference_code(path))
        """Content of a file, given its path and how many times it was asked for before."""
        self.asked: list[str] = []
        self.written: dict[str, int] = {}
        self.before_answering: Callable[[str], None] = lambda _: None

    def __call__(self, request: CompletionRequest) -> str:
        prompt = request.messages[0].content
        name, answer = next(
            (name, answer) for sign, name, answer in self._answers() if sign in prompt
        )
        self.asked.append(name)
        self.before_answering(name)
        return answer(prompt)

    def _answers(self) -> list[tuple[str, str, Callable[[str], str]]]:
        """What identifies each question, from the most specific to the least."""
        return [
            ("Write the file ", "code", self._code),
            (" has a defect.", "correction", self._code),
            ("Describe the product and its functional", "product", lambda _: _json(PRODUCT)),
            ("Now complete the analysis", "qualities", lambda _: _json(QUALITY)),
            (architect.DATA_MODEL_GUIDE, "data", lambda _: architect.example("data")),
            (architect.REPORTS_GUIDE, "reports", lambda _: architect.example("reports")),
            (architect.INTERFACE_GUIDE, "interface", lambda _: architect.example("interface")),
            ('Fill "coverage"', "plan", lambda _: json.dumps(plan_draft())),
            ("Interface tests that exist", "scenarios", _scenarios),
            ("Write the user guide", "guide", lambda _: _guide()),
            ("Review the code of the task", "review", lambda _: '{"findings": []}'),
            ("Audit how the application", "security", lambda _: '{"findings": []}'),
            ("The cause is in one of these files", "diagnosis", _diagnosis),
        ]

    def _code(self, prompt: str) -> str:
        found = re.search(r"(?:Write the file|The file) (\S+?)(?:\.\n| has a defect)", prompt)
        assert found, prompt[:200]
        path = found.group(1)
        times = self.written.get(path, 0)
        self.written[path] = times + 1
        return f"```\n{self.write(path, times)}\n```"


def plan_draft() -> dict[str, object]:
    work = [t for t in planner.outline_plan(BLUEPRINT).tasks if t.kind.is_development]
    return {
        "tasks": [{"task": t.key, "priority": "must", "notes": f"Mind {t.key}."} for t in work],
        "coverage": [
            {"criterion": "AC-1.1", "tasks": ["BE-3", "FE-2"]},
            {"criterion": "AC-1.2", "tasks": ["FE-2"]},
            {"criterion": "AC-2.1", "tasks": ["BE-4", "FE-1"]},
        ],
    }


def spending_draft() -> AcceptanceDraft:
    text = json.dumps(qa_engineer.EXAMPLE).replace("AC-9.1", "AC-2.1")
    draft = AcceptanceDraft.model_validate_json(text)
    draft.interface = []
    return draft


def _scenarios(prompt: str) -> str:
    if "AC-2.1" in prompt:
        return _json(spending_draft())
    tests = {
        "AC-1.1": "Books: creates a book",
        "AC-1.2": "Books: does not send a book with missing data",
    }
    proofs = [{"criterion": key, "tests": [name]} for key, name in tests.items()]
    return json.dumps({"scenarios": [], "interface": proofs, "manual": []})


def _guide() -> str:
    guide = manual.derived_guide(BLUEPRINT)
    tasks = [{"title": t.title, "page": t.page, "steps": t.steps} for t in guide.tasks]
    return json.dumps({"introduction": BLUEPRINT.summary, "tasks": tasks, "good_to_know": []})


def _diagnosis(prompt: str) -> str:
    suspects = re.findall(r"(?:backend|frontend)/\S+?\.(?:py|tsx)(?=:\n```)", prompt)
    return json.dumps({"file": suspects[0], "cause": "It is wrong", "change": "Do it right"})


def _json(draft: object) -> str:
    return draft.model_dump_json()  # type: ignore[attr-defined, no-any-return]
