"""The one stack of generated applications, and how to notice that somebody asks for another."""

import re

STACK = ("React", "TypeScript", "FastAPI", "SQLite")

_DISTINCTIVE = (
    *("AngularJS", "SvelteKit", "Vue.js", "Next.js", "Nuxt", "jQuery", "React Native"),
    *("Django", "Express.js", "Node.js", "NestJS", "Spring Boot", "Laravel", "Ruby on Rails"),
    *("PHP", "Kotlin", "C#", ".NET", "WordPress", "GraphQL", "Firebase", "Supabase", "Redis"),
    *("PostgreSQL", "Postgres", "MySQL", "MariaDB", "MongoDB"),
)
_ALSO_WORDS = ("Angular", "Svelte", "Vue", "Flutter", "Electron", "Flask", "Java", "Swift", "Rust")
"""Names that mean something else in lower case, or in another language."""

_IN_THE_BROWSER = re.compile(
    r"\b(?:local|session)\s?storage\b|\bindexed\s?db\b|\bstor\w+\b[^.]{0,40}\bin the browser\b",
    re.IGNORECASE,
)


def other_technologies(text: str) -> list[str]:
    """Technologies that a text names and that applications are not built with."""
    found = [name for name in _DISTINCTIVE if re.search(_alone(name), text, re.IGNORECASE)]
    return found + [
        name
        for name in _ALSO_WORDS
        if re.search(_alone(name), text) and not any(other.startswith(name) for other in found)
    ]


def kept_in_the_browser(text: str) -> bool:
    """Whether a text supposes that data lives in the browser. It always lives in the server."""
    return _IN_THE_BROWSER.search(text) is not None


def _alone(name: str) -> str:
    return rf"(?<![\w.]){re.escape(name)}(?![\w#+])"
