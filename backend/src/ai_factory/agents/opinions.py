"""Opinions of a model about code, kept honest by the quotes they must contain."""

from typing import Annotated, Literal

from pydantic import Field

from ai_factory.agents.answers import Question, ask_structured
from ai_factory.agents.gateway import ModelGateway
from ai_factory.domain.requirements import Draft, LongText, ShortText
from ai_factory.persistence.models import Finding
from ai_factory.quality.audit import OPINION


class OpinionDraft(Draft):
    file: str
    severity: Literal["high", "medium", "low"]
    title: ShortText
    evidence: Annotated[str, Field(min_length=4, max_length=300)]
    """A line copied from the file."""
    problem: LongText
    recommendation: LongText


class ReviewDraft(Draft):
    findings: Annotated[list[OpinionDraft], Field(max_length=4)]


def ask_opinion(gateway: ModelGateway, asked: Question, sources: dict[str, str]) -> ReviewDraft:
    """Ask for findings about some files. Each one must quote code that exists."""
    return ask_structured(
        gateway, asked, ReviewDraft, lambda draft: review_opinions(draft, sources)
    )


def review_opinions(draft: ReviewDraft, sources: dict[str, str]) -> list[str]:
    """An opinion must point at code that exists. Otherwise nobody can check it."""
    issues = []
    for item in draft.findings:
        if item.file not in sources:
            issues.append(f"'{item.title}': 'file' must be one of: {', '.join(sources)}.")
        elif find_line(sources[item.file], item.evidence) is None:
            issues.append(
                f"'{item.title}': the evidence is not in {item.file}. Copy one line exactly as it "
                "is, or remove the finding."
            )
    return issues


def opinions(
    agent: str, category: str, draft: ReviewDraft, sources: dict[str, str]
) -> list[Finding]:
    return [
        Finding(
            agent=agent,
            source=OPINION,
            category=category,
            severity=item.severity,
            title=item.title,
            description=item.problem,
            path=item.file,
            line=find_line(sources[item.file], item.evidence),
            evidence=item.evidence.strip(),
            recommendation=item.recommendation,
        )
        for item in draft.findings
    ]


def find_line(source: str, evidence: str) -> int | None:
    """Line where a quote starts, ignoring spaces."""
    wanted = _squeezed(evidence.strip().splitlines()[0]) if evidence.strip() else ""
    if not wanted:
        return None
    for number, line in enumerate(source.splitlines(), start=1):
        if wanted in _squeezed(line):
            return number
    return None


def _squeezed(text: str) -> str:
    return "".join(text.split())
