"""Сборка шагов: защита → правила → LLM → правила → восстановление → проверки."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import llm
from .lang import detect
from .detector import Report, analyze
from .protect import protect
from .rules import apply_rules

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
LATIN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9+#.-]*[A-Za-z0-9+#]|\b[A-Za-z]\b")


@dataclass
class Result:
    text: str
    before: Report
    after: Report
    warnings: list[str] = field(default_factory=list)
    lang: str = "ru"


def _lost_terms(src: str, out: str) -> set[str]:
    return {w.lower() for w in LATIN_RE.findall(src)} - {w.lower() for w in LATIN_RE.findall(out)}


def _check_preserved(src: str, out: str, lang: str = "ru") -> list[str]:
    warns = []
    lost_nums = set(NUM_RE.findall(src)) - set(NUM_RE.findall(out))
    if lost_nums:
        warns.append("пропали числа: " + ", ".join(sorted(lost_nums)))
    lost = _lost_terms(src, out) if lang == "ru" else set()  # в английском все слова латиницей
    if lost:
        warns.append("пропали термины: " + ", ".join(sorted(lost)))
    return warns


def humanize(text: str, *, use_llm: bool = True, model: str = llm.DEFAULT_MODEL,
             host: str = llm.DEFAULT_HOST, temperature: float = 0.6, max_attempts: int = 3, lang: str = "auto") -> Result:
    if lang == "auto":
        lang = detect(text)
    prot = protect(text)
    before = analyze(prot.text, lang)
    out = apply_rules(prot.text, lang)
    warnings: list[str] = []

    if use_llm:
        hints = analyze(out, lang).hints()
        terms = sorted(set(LATIN_RE.findall(prot.text)), key=str.lower) if lang == "ru" else []
        extra, best = "", None
        for attempt in range(max_attempts):
            candidate = llm.rewrite(out, hints, model=model, host=host, extra=extra, lang=lang,
                                    temperature=temperature if attempt == 0 else 0.3)
            missing = prot.missing_placeholders(candidate)
            lost = _lost_terms(prot.text, candidate) if lang == "ru" else set()
            if not missing:
                best = candidate
                if not lost:
                    break
            notes = []
            if missing:
                labels = ", ".join(f"⟦{i}⟧" for i in range(len(prot.fragments)))
                notes.append(f"в ответе обязательно должны быть метки {labels}, каждая ровно один раз")
            if lost:
                notes.append("сохрани без перевода термины: " + ", ".join(terms))
            extra = "ВНИМАНИЕ: " + "; ".join(notes) + "."
        if best is None:
            warnings.append("модель потеряла фрагменты кода/ссылок — оставлен результат правил без LLM")
        else:
            out = apply_rules(best, lang)

    result_text = prot.restore(out)
    warnings += _check_preserved(text, result_text, lang)
    after = analyze(protect(result_text).text, lang)
    return Result(result_text, before, after, warnings, lang)
