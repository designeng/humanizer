"""Определение языка текста: русский или английский."""

from __future__ import annotations

import re

SUPPORTED = ("ru", "en")
_CYR = re.compile(r"[А-Яа-яЁё]")
_LAT = re.compile(r"[A-Za-z]")
_SKIP = re.compile(r"```.*?```|`[^`\n]+`|https?://\S+|⟦\d+⟧", re.S)


def detect(text: str) -> str:
    """'ru', если кириллицы не меньше трети букв (латиница в технических текстах — термины), иначе 'en'."""
    prose = _SKIP.sub(" ", text)
    cyr, lat = len(_CYR.findall(prose)), len(_LAT.findall(prose))
    if cyr + lat == 0:
        return "ru"
    return "ru" if cyr / (cyr + lat) >= 0.33 else "en"
