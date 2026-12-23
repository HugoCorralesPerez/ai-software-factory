"""A rough notion of "these two texts are about the same thing".

It is used to notice omissions, never to decide anything important, so shared words are enough.
"""

import re

_COMMON_WORDS = frozenset(
    [
        *("able", "allow", "also", "application", "build", "each", "from", "have", "include"),
        *("must", "should", "system", "that", "their", "them", "they", "this", "user", "users"),
        *("view", "when", "which", "will", "with", "your", "given", "then"),
    ]
)


def key_words(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]{4,}", text.lower())
    return {word for word in words if word not in _COMMON_WORDS}


def shared_words(wanted: str, text: str) -> int:
    """How many key words of ``wanted`` appear in ``text``, in any of their forms."""
    present = key_words(text)
    return sum(any(_same_word(a, b) for b in present) for a in key_words(wanted))


def covers(text: str, wanted: str) -> bool:
    """Whether ``text`` seems to deal with ``wanted``: it shares at least half its key words."""
    words = key_words(wanted)
    return not words or shared_words(wanted, text) * 2 >= len(words)


def _same_word(a: str, b: str) -> bool:
    """``categorize`` and ``categories``, ``spending`` and ``spend``."""
    size = min(len(a), len(b), 5)
    return a[:size] == b[:size]
