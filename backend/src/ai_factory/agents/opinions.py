"""Opinions of a model about code, kept honest by the quotes they must contain."""

from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

from ai_factory.agents.answers import Question, ask_structured
from ai_factory.agents.gateway import ModelGateway
from ai_factory.domain.requirements import Draft, LongText, ShortText
from ai_factory.persistence.models import Finding
from ai_factory.quality.audit import OPINION

_LONGEST_QUOTE = 300


def _one_line(value: object) -> object:
    """The first line of a quote is enough to find it, and models add code marks around it."""
    if not isinstance(value, str):
        return value
    lines = [line.strip().strip("`").strip() for line in value.splitlines()]
    return next((line for line in lines if line), "")[:_LONGEST_QUOTE]


class OpinionDraft(Draft):
    file: str
    severity: Literal["high", "medium", "low"]
    title: ShortText
    evidence: Annotated[str, Field(max_length=_LONGEST_QUOTE), BeforeValidator(_one_line)]
    """A line copied from the file."""
    problem: LongText
    recommendation: LongText


class ReviewDraft(Draft):
    findings: Annotated[list[OpinionDraft], Field(max_length=4)]


@dataclass(frozen=True)
class Reading:
    """What a model says after reading some files."""

    findings: list[Finding] = field(default_factory=list)
    discarded: int = 0
    """Opinions that quoted code that does not exist, so nobody could check them."""


def read_code(gateway: ModelGateway, asked: Question, sources: dict[str, str]) -> Reading:
    """Ask for problems in some files. Each one must point at code that exists."""
    draft = ask_structured(gateway, asked, ReviewDraft)
    findings = [
        Finding(
            agent=asked.agent,
            source=OPINION,
            category="logic",
            severity=item.severity,
            title=item.title,
            description=item.problem,
            path=place[0],
            line=place[1],
            evidence=item.evidence,
            recommendation=item.recommendation,
        )
        for item in draft.findings
        if (place := _locate(item, sources)) is not None
    ]
    return Reading(findings, discarded=len(draft.findings) - len(findings))


def summary_of(readings: list[Reading]) -> str:
    """What to say about the opinions that were left out, if there were any."""
    discarded = sum(reading.discarded for reading in readings)
    if not discarded:
        return ""
    plural = "s" if discarded > 1 else ""
    return f"; {discarded} remark{plural} left out for quoting code that does not exist"


def _locate(item: OpinionDraft, sources: dict[str, str]) -> tuple[str, int] | None:
    """File and line of the quote. A quote says better than a name which file it talks about."""
    first = [item.file] if item.file in sources else []
    for path in dict.fromkeys([*first, *sources]):
        line = _find_line(sources[path], item.evidence)
        if line is not None:
            return path, line
    return None


def _find_line(source: str, quote: str) -> int | None:
    """Line where a quote is, ignoring spaces. Something too short could be anywhere."""
    wanted = _squeezed(quote)
    if len(wanted) < 4:
        return None
    for number, line in enumerate(source.splitlines(), start=1):
        if wanted in _squeezed(line):
            return number
    return None


def _squeezed(text: str) -> str:
    return "".join(text.split())
