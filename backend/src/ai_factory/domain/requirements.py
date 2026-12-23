"""Product requirements: what the Product Analyst delivers.

Agents fill in *drafts*: flat, fully explicit structures that a small local model can complete under
grammar-constrained decoding. The platform then normalises a draft into the canonical document,
assigning identifiers itself so that references can never dangle.
"""

import re
from collections.abc import Callable, Iterable
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


def shorten_to(limit: int) -> BeforeValidator:
    """Cut a text that is too long instead of rejecting it. A model cannot count characters."""

    def shorten(value: object) -> object:
        if not isinstance(value, str) or len(value.strip()) <= limit:
            return value
        return value.strip()[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"

    return BeforeValidator(shorten)


def identifier(pattern: str) -> BeforeValidator:
    """Keep the identifier when a model copies the whole line: ``BE-1 Database models. Define``."""
    start = re.compile(rf"\s*({pattern})\b")

    def only(value: object) -> object:
        match = start.match(value) if isinstance(value, str) else None
        return match[1] if match else value

    return BeforeValidator(only)


ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=160),
    shorten_to(160),
]
Sentence = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=4, max_length=300),
    shorten_to(300),
]
LongText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=8, max_length=1200),
    shorten_to(1200),
]


class Draft(BaseModel):
    """Base for structures produced by a model: unknown keys are rejected, nothing is implied."""

    model_config = ConfigDict(extra="forbid")


class Priority(StrEnum):
    MUST = "must"
    SHOULD = "should"
    COULD = "could"


NonFunctionalCategory = Literal[
    "performance", "security", "usability", "reliability", "accessibility", "maintainability"
]
Impact = Literal["low", "medium", "high"]


class CriterionDraft(Draft):
    given: ShortText
    when: ShortText
    then: ShortText


class FunctionalDraft(Draft):
    title: ShortText
    description: LongText
    priority: Priority
    acceptance_criteria: Annotated[list[CriterionDraft], Field(min_length=1, max_length=4)]


class ProductDraft(Draft):
    """First half of the analysis: the product and what it must do."""

    product_name: ShortText
    summary: LongText
    problem: LongText
    target_users: Annotated[list[ShortText], Field(min_length=1, max_length=4)]
    functional: Annotated[list[FunctionalDraft], Field(min_length=2, max_length=14)]


class NonFunctionalDraft(Draft):
    category: NonFunctionalCategory
    description: LongText


class AmbiguityDraft(Draft):
    question: ShortText
    assumption: LongText
    impact: Impact


class EdgeCaseDraft(Draft):
    situation: ShortText
    expected_behavior: ShortText


class QualityDraft(Draft):
    """Second half of the analysis: qualities, open questions and limits of the product."""

    non_functional: Annotated[list[NonFunctionalDraft], Field(min_length=2, max_length=8)]
    ambiguities: Annotated[list[AmbiguityDraft], Field(min_length=1, max_length=8)]
    edge_cases: Annotated[list[EdgeCaseDraft], Field(min_length=2, max_length=10)]
    out_of_scope: Annotated[list[ShortText], Field(min_length=0, max_length=8)]


class AcceptanceCriterion(BaseModel):
    id: str
    requirement_id: str
    given: str
    when: str
    then: str

    @property
    def sentence(self) -> str:
        return f"Given {self.given}, when {self.when}, then {self.then}."


class FunctionalRequirement(BaseModel):
    id: str
    title: str
    description: str
    priority: Priority


class NonFunctionalRequirement(BaseModel):
    id: str
    category: NonFunctionalCategory
    description: str


class Ambiguity(BaseModel):
    question: str
    assumption: str
    impact: Impact


class EdgeCase(BaseModel):
    situation: str
    expected_behavior: str


class RequirementsSpec(BaseModel):
    """Canonical requirements document of a run."""

    product_name: str
    summary: str
    problem: str
    target_users: list[str]
    functional: list[FunctionalRequirement]
    non_functional: list[NonFunctionalRequirement]
    acceptance_criteria: list[AcceptanceCriterion]
    ambiguities: list[Ambiguity]
    edge_cases: list[EdgeCase]
    out_of_scope: list[str]

    @classmethod
    def from_drafts(cls, product: ProductDraft, quality: QualityDraft) -> "RequirementsSpec":
        functional: list[FunctionalRequirement] = []
        criteria: list[AcceptanceCriterion] = []
        for number, item in enumerate(product.functional, start=1):
            requirement_id = f"FR-{number}"
            functional.append(
                FunctionalRequirement(
                    id=requirement_id,
                    title=item.title,
                    description=item.description,
                    priority=item.priority,
                )
            )
            criteria.extend(
                AcceptanceCriterion(
                    id=f"AC-{number}.{position}",
                    requirement_id=requirement_id,
                    given=_clause(criterion.given, "given"),
                    when=_clause(criterion.when, "when"),
                    then=_clause(criterion.then, "then"),
                )
                for position, criterion in enumerate(item.acceptance_criteria, start=1)
            )
        return cls(
            product_name=product.product_name,
            summary=product.summary,
            problem=product.problem,
            target_users=_distinct(product.target_users, str),
            functional=functional,
            non_functional=[
                NonFunctionalRequirement(
                    id=f"NFR-{number}", category=item.category, description=item.description
                )
                for number, item in enumerate(quality.non_functional, start=1)
            ],
            acceptance_criteria=criteria,
            ambiguities=[
                Ambiguity(**item.model_dump())
                for item in _distinct(quality.ambiguities, lambda item: item.question)
            ],
            edge_cases=[
                EdgeCase(**item.model_dump())
                for item in _distinct(quality.edge_cases, lambda item: item.situation)
            ],
            out_of_scope=_distinct(quality.out_of_scope, str),
        )

    def criterion(self, criterion_id: str) -> AcceptanceCriterion | None:
        return next((c for c in self.acceptance_criteria if c.id == criterion_id), None)

    def criteria_for(self, requirement_id: str) -> list[AcceptanceCriterion]:
        return [c for c in self.acceptance_criteria if c.requirement_id == requirement_id]


def _distinct[T](items: Iterable[T], text: Callable[[T], str]) -> list[T]:
    """The first of each. Small models fill a list by saying the same thing again."""
    known: dict[str, T] = {}
    for item in items:
        known.setdefault(" ".join(re.findall(r"\w+", text(item).lower())), item)
    return list(known.values())


def _clause(text: str, keyword: str) -> str:
    """Models often repeat the keyword ("Given the user..."); the document adds it itself."""
    cleaned = text.strip().rstrip(".")
    if cleaned.lower().startswith(keyword + " "):
        cleaned = cleaned[len(keyword) + 1 :]
    if cleaned[:2].isupper() or not cleaned:
        return cleaned
    return cleaned[:1].lower() + cleaned[1:]
