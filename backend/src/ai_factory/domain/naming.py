"""Name conversions shared by every code generator.

Generated files, tests, API clients and agent prompts must agree on names. They all derive them from
these functions instead of each one deciding how to spell "budget categories".
"""

import re

_IRREGULAR_PLURALS = {
    "person": "people",
    "child": "children",
    "man": "men",
    "woman": "women",
    "mouse": "mice",
    "datum": "data",
    "criterion": "criteria",
    "analysis": "analyses",
}
_IRREGULAR_SINGULARS = {plural: singular for singular, plural in _IRREGULAR_PLURALS.items()}
_UNCOUNTABLE = {"equipment", "information", "inventory", "news", "series", "software", "staff"}

_WORD_BOUNDARY = re.compile(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*\Z")


def words(name: str) -> list[str]:
    return [part.lower() for part in _WORD_BOUNDARY.split(name) if part]


def to_snake(name: str) -> str:
    return "_".join(words(name))


def to_pascal(name: str) -> str:
    return "".join(word.capitalize() for word in words(name))


def to_camel(name: str) -> str:
    pascal = to_pascal(name)
    return pascal[:1].lower() + pascal[1:]


def to_kebab(name: str) -> str:
    return "-".join(words(name))


def humanize(name: str) -> str:
    """``category_id`` -> ``Category``; ``monthly_limit`` -> ``Monthly limit``."""
    parts = words(name)
    if len(parts) > 1 and parts[-1] == "id":
        parts = parts[:-1]
    text = " ".join(parts)
    return text[:1].upper() + text[1:]


def with_article(noun: str) -> str:
    """``author`` -> ``an author``."""
    return f"{'an' if noun[:1].lower() in 'aeiou' else 'a'} {noun}"


def singularize(word: str) -> str:
    lower = word.lower()
    if lower in _UNCOUNTABLE:
        return lower
    if lower in _IRREGULAR_SINGULARS:
        return _IRREGULAR_SINGULARS[lower]
    if lower.endswith("ies") and len(lower) > 4:
        return lower[:-3] + "y"
    if lower.endswith(("sses", "shes", "ches", "xes", "zes")):
        return lower[:-2]
    if lower.endswith("s") and not lower.endswith(("ss", "us", "is")):
        return lower[:-1]
    return lower


def pluralize(word: str) -> str:
    lower = word.lower()
    if lower in _UNCOUNTABLE or lower in _IRREGULAR_SINGULARS:
        return lower
    if lower in _IRREGULAR_PLURALS:
        return _IRREGULAR_PLURALS[lower]
    if lower.endswith("y") and lower[-2:-1] not in "aeiou":
        return lower[:-1] + "ies"
    if lower.endswith(("s", "x", "z", "ch", "sh")):
        return lower + "es"
    return lower + "s"


def singular_snake(name: str) -> str:
    parts = words(name)
    return "_".join([*parts[:-1], singularize(parts[-1])]) if parts else ""


def plural_snake(name: str) -> str:
    parts = words(singular_snake(name))
    return "_".join([*parts[:-1], pluralize(parts[-1])]) if parts else ""


def is_identifier(name: str) -> bool:
    return bool(_IDENTIFIER.match(name))


def slugify(text: str, *, max_length: int = 48) -> str:
    slug = "-".join(words(text))
    if len(slug) <= max_length:
        return slug or "app"
    return slug[:max_length].rsplit("-", 1)[0]
