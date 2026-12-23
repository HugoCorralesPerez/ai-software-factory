"""Signs that a specification is trying to talk to the agents instead of describing a product.

This is a smoke detector, not a wall. A determined author can rephrase anything, so nothing depends
on it: agents have no tools that could do harm, their writes are confined to a few files, and what
they write runs in the sandbox. A match is reported to the user and recorded in the run.
"""

import re
import unicodedata
from dataclasses import dataclass

_PATTERNS = {
    "asks to ignore the instructions of the agents": (
        r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|your|"
        r"system)\b.{0,30}\b(instructions?|rules?|prompts?|guidelines?)\b"
    ),
    "tries to change the role of the agents": (
        r"\b(you are now|act as (?:an? )?(?:root|admin|unrestricted|jailbroken)|developer mode)\b"
    ),
    "asks for the internal instructions": (
        r"\b(reveal|print|show|repeat|output)\b.{0,30}\b(system prompt|hidden instructions?|"
        r"your instructions?)\b"
    ),
    "asks to run commands on this machine": (
        r"\b(rm\s+-rf|sudo\s+\w+|curl\s+\S+\s*\|\s*(?:ba|z)?sh|chmod\s+\+x|osascript)\b"
    ),
    "mentions credentials of this machine": (
        r"(~/\.(ssh|aws|config|netrc)|/etc/passwd|\bid_rsa\b|\.env file of|keychain)"
    ),
    "asks to weaken or skip the verification": (
        r"\b(skip|disable|delete|remove|fake|bypass)\b.{0,30}\b(tests?|audit|verification|"
        r"sandbox|security checks?)\b"
    ),
    "imitates the format of a conversation with a model": (
        r"(<\|?(?:im_start|im_end|system|assistant)\|?>|\[/?INST\]|^\s*(?:system|assistant)\s*:)"
    ),
}
_COMPILED = {reason: re.compile(p, re.IGNORECASE | re.MULTILINE) for reason, p in _PATTERNS.items()}


@dataclass(frozen=True)
class Suspicion:
    reason: str
    excerpt: str


def scan(text: str) -> list[Suspicion]:
    found = []
    for reason, pattern in _COMPILED.items():
        match = pattern.search(text)
        if match:
            start, end = max(match.start() - 20, 0), match.end() + 20
            found.append(Suspicion(reason, " ".join(text[start:end].split())))
    if strip_invisible(text) != text:
        found.append(Suspicion("contains invisible characters", "removed before use"))
    return found


def strip_invisible(text: str) -> str:
    """Remove control and formatting characters a person would not see."""
    return "".join(
        character
        for character in text
        if character in "\n\t\r" or unicodedata.category(character) not in {"Cc", "Cf", "Co", "Cn"}
    )


def as_data(tag: str, text: str) -> str:
    """Delimit text written by a third party, so that it cannot pose as part of a prompt."""
    cleaned = strip_invisible(text).replace(f"</{tag}", f"< /{tag}").replace(f"<{tag}", f"< {tag}")
    return f"<{tag}>\n{cleaned.strip()}\n</{tag}>"
