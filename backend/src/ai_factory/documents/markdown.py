"""The little Markdown the documents need."""

from collections.abc import Iterable, Sequence


def cell(value: object) -> str:
    """Text that cannot break a table."""
    return " ".join(str(value).replace("|", "\\|").split())


def table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [
        f"| {' | '.join(headers)} |",
        f"| {' | '.join('---' for _ in headers)} |",
        *(f"| {' | '.join(cell(value) for value in row)} |" for row in rows),
    ]
    return "\n".join(lines)


def bullets(items: Iterable[object]) -> str:
    return "\n".join(f"- {' '.join(str(item).split())}" for item in items)


def document(title: str, *parts: str) -> str:
    """A document from its non-empty parts."""
    return "\n\n".join([f"# {title}", *(part.strip() for part in parts if part.strip())]) + "\n"


def section(title: str, body: str) -> str:
    """A section, or nothing if there is nothing to say."""
    return f"## {title}\n\n{body.strip()}" if body.strip() else ""


def mermaid(code: str) -> str:
    return f"```mermaid\n{code.strip()}\n```"


def diagram_text(text: str) -> str:
    """Text that is safe inside a quoted Mermaid label."""
    return " ".join(text.replace('"', "'").replace("#", "").split())


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
