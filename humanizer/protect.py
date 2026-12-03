"""Маскирование фрагментов, которые нельзя менять: код, inline-код, URL."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PLACEHOLDER_RE = re.compile(r"⟦(\d+)⟧")

_PATTERNS = [
    re.compile(r"```.*?```", re.S),          # блоки кода
    re.compile(r"`[^`\n]+`"),                 # inline-код
    re.compile(r"https?://\S+[^\s.,;:!?)»\"']"),  # URL
]


@dataclass
class Protected:
    text: str
    fragments: list[str] = field(default_factory=list)

    def restore(self, text: str) -> str:
        return PLACEHOLDER_RE.sub(lambda m: self.fragments[int(m.group(1))], text)

    def missing_placeholders(self, text: str) -> list[int]:
        found = [int(m) for m in PLACEHOLDER_RE.findall(text)]
        return [i for i in range(len(self.fragments)) if found.count(i) != 1]


def protect(text: str) -> Protected:
    fragments: list[str] = []

    def sub(m: re.Match) -> str:
        fragments.append(m.group(0))
        return f"⟦{len(fragments) - 1}⟧"

    for pat in _PATTERNS:
        text = pat.sub(sub, text)
    return Protected(text, fragments)
