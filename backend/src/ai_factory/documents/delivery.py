"""The delivery report: what is handed over, in which state and what is missing."""

from collections.abc import Sequence

from ai_factory.agents.profiles import display_name
from ai_factory.delivery.gates import Gate
from ai_factory.documents.markdown import bullets, document, section, table
from ai_factory.domain.blueprint import Blueprint
from ai_factory.persistence.models import Run, Task


def delivery_report(
    blueprint: Blueprint,
    run: Run,
    gates: Sequence[Gate],
    tasks: Sequence[Task],
    limits: Sequence[str],
) -> str:
    ready = all(gate.passed for gate in gates)
    failed = [gate for gate in gates if not gate.passed]
    verdict = (
        "**Released.** Every gate passed."
        if ready
        else "**Not released.** The package is partial: "
        + "; ".join(f"{gate.title.lower()} ({gate.detail})" for gate in failed)
        + "."
    )
    return document(
        f"{blueprint.app_name}: delivery report",
        verdict,
        section(
            "Release gates",
            table(
                ["Gate", "Result", "Detail"],
                [(g.title, "passed" if g.passed else "**failed**", g.detail) for g in gates],
            ),
        ),
        section(
            "Tasks",
            table(
                ["Task", "Title", "Agent", "Status", "Attempts"],
                [(t.key, t.title, display_name(t.agent), t.status, t.attempts) for t in tasks],
            ),
        ),
        section(
            "Contents",
            bullets(
                [
                    "Source code of the backend and the frontend, with their tests",
                    "Compiled interface, ready to be served",
                    "README, user guide and technical guide",
                    "Requirements, architecture and contract of the application",
                    "Reports of the tests and the audit",
                ]
            ),
        ),
        section("Known limitations", bullets(limits)),
        section("Origin", f"Run `{run.id}`, model {run.model} ({run.provider})."),
    )
