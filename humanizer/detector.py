"""Детектор признаков «машинного» стиля в русском техническом тексте."""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass

from .protect import PLACEHOLDER_RE

I = re.I | re.U


@dataclass(frozen=True)
class Pattern:
    code: str
    regex: re.Pattern
    hint: str
    weight: float = 1.0


def _p(code: str, regex: str, hint: str, weight: float = 1.0) -> Pattern:
    return Pattern(code, re.compile(regex, I), hint, weight)


PATTERNS: list[Pattern] = [
    # Вводная вода
    _p("filler", r"\b(?:стоит|важно|следует|необходимо|нужно|хочется|хотелось бы)\s+"
       r"(?:отметить|подчеркнуть|упомянуть|учитывать|понимать|помнить|сказать)\b",
       "вводная фраза-пустышка — удалить", 2),
    _p("filler", r"\bкак (?:уже )?было (?:сказано|упомянуто|отмечено)\b", "отсылка «как было сказано» — удалить", 2),
    _p("filler", r"\b(?:нельзя не отметить|не секрет|само собой разумеется)\b", "штамп — удалить", 2),
    _p("filler", r"\bв (?:современном|сегодняшнем) (?:мире|цифровом мире)\b", "«в современном мире» — удалить", 2),
    _p("filler", r"\bдавайте (?:рассмотрим|разберёмся|разберемся|подробнее)\b", "«давайте рассмотрим» — начать сразу с сути", 1.5),
    _p("filler", r"\b(?:в заключение|подводя итог\w*|в итоге можно сказать)\b", "шаблонный вывод", 1.5),
    _p("filler", r"\bтаким образом\b", "«таким образом» — чаще всего лишнее", 1),
    # Канцелярит
    _p("bureau", r"\bявля(?:ется|ются|лся|лась|лось|лись)\b", "«является» — заменить на тире или глагол", 1.5),
    _p("bureau", r"\bосуществ\w*", "«осуществлять» — «делать», «выполнять»", 1.5),
    _p("bureau", r"\bданн(?:ый|ая|ое|ые|ого|ой|ому|ым|ыми|ых|ую|ом)\b", "«данный» — «этот»", 1),
    _p("bureau", r"\b(?:на сегодняшний день|в настоящее время|в данный момент)\b", "«сейчас», «сегодня»", 1),
    _p("bureau", r"\b(?:в случае,? если|для того,? чтобы|в связи с тем,? что|ввиду того,? что|при помощи)\b",
       "громоздкий союз — упростить", 1),
    _p("bureau", r"\bиме(?:ет|ют) возможность\b", "«имеет возможность» — «может»", 1),
    _p("bureau", r"\bобладает\b", "«обладает» — «есть», «умеет»", 1),
    _p("bureau", r"\bпроизвод(?:ить|ит|ят|ится|ятся)\s+\w+(?:ку|ние|ция|цию)\b", "отглагольное сочетание — заменить глаголом", 1),
    # Наукообразие
    _p("academic", r"\bв (?:процессе|ходе|рамках) [а-яё]+", "«в процессе/в ходе/в рамках X» — «при», «во время», глагол", 1.5),
    _p("academic", r"\bстало (?:очевидно|понятно|ясно),? что\b", "«стало очевидно, что» — сказать прямо", 1.5),
    _p("academic", r"\b(?:необходимо|требуется|представляется)\s+[а-яё]+(?:ть|ться)\b", "безличное «необходимо делать» — назвать, кто делает", 1),
    _p("academic", r"\bс точки зрения\b", "«с точки зрения» — часто лишнее", 1),
    _p("academic", r"\bнепосредственно\b", "«непосредственно» — обычно лишнее", 1),
    _p("academic", r"\b(?:основное |особое |пристальное )?внимание уделял\w*|\bуделял\w* (?:основное |особое )?внимание\b",
       "«уделялось внимание» — заменить глаголом", 1.5),
    _p("academic", r"\bпо мере [а-яё]+(?:ния|ции|ия)\b", "«по мере внедрения» — «когда/пока»", 1),
    _p("academic", r"\bпозволя\w* [а-яё]+(?:ть|ться)\b", "«позволяет делать» — сказать, что делает сам субъект", 1),
    _p("academic", r"\bа также\b", "«а также» — часто хватает «и»", 0.5),
    # Рекламные штампы
    _p("hype", r"\b(?:игра\w*|сыгра\w*) (?:ключев|важн|значительн|решающ)\w* рол\w*", "«играет ключевую роль» — штамп", 2),
    _p("hype", r"\bширок\w* (?:спектр|круг|набор) (?:возможностей|задач|функций|инструментов)\b", "«широкий спектр» — конкретизировать", 2),
    _p("hype", r"\b(?:мощн\w*|гибк\w*|надёжн\w*|надежн\w*|удобн\w*|эффективн\w*)\b", "оценочное прилагательное — нужен факт вместо оценки", 0.5),
    _p("hype", r"\b(?:незаменим\w*|революционн\w*|уникальн\w*|бесшовн\w*|первоклассн\w*)\b", "рекламное слово", 1.5),
    _p("hype", r"\bне просто\b[^.!?\n]{1,60}?,\s*(?:а|это)\b", "конструкция «не просто X, а Y»", 2),
    _p("hype", r"\bпозволяет (?:эффективно|значительно|существенно)\b", "«позволяет эффективно» — штамп", 1.5),
    # Связки
    _p("connector", r"(?:^|[.!?]\s+)(?:кроме того|более того|помимо этого|также|при этом|в свою очередь)\b",
       "связка в начале предложения — чаще всего лишняя", 0.7),
    # Хвосты чат-бота
    _p("chatbot", r"\b(?:надеюсь,? (?:это|эта информация|данная информация)|если у вас (?:возникнут|остались|есть)"
       r"(?: какие-либо)? вопросы|не стесняйтесь|удачи в|отличный вопрос)\b", "хвост чат-бота — удалить", 3),
]

EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅]")
BOLD_RE = re.compile(r"\*\*[^*\n]+\*\*")
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё][\w-]*")
NOMINAL_RE = re.compile(r"\b[а-яё]{4,}(?:ние|ния|нию|нием|нии|ний|ция|ции|цию|цией|ций)\b", I)
REFLEXIVE_RE = re.compile(r"\b[а-яё]{3,}(?:ется|ются|ится|ятся|ался|алась|алось|ались)\b", I)
# 3+ подряд слов в форме родительного падежа существительного: «проверку поведения приложения выполнения»
_GEN = r"[а-яё]{3,}(?:ния|ции|ости|ства|тия|ения|ений|ний|ций|остей|ов|ей)"
GENITIVE_CHAIN_RE = re.compile(rf"\b{_GEN}(?:\s+(?:[а-яё]+(?:ого|его|ой|ей|ых|их)\s+)?{_GEN}){{2,}}\b", I)
LONG_SENTENCE = 28
SENT_SPLIT_RE =re.compile(r"(?<=[.!?…])\s+(?=[«\"(A-ZА-ЯЁ0-9⟦])")


@dataclass
class Finding:
    code: str
    text: str
    hint: str
    weight: float
    start: int


@dataclass
class Report:
    findings: list[Finding]
    stats: dict[str, float]
    score: int

    def hints(self) -> list[str]:
        seen, out = set(), []
        for f in self.findings:
            key = (f.text.lower(), f.hint)
            if key not in seen:
                seen.add(key)
                out.append(f"«{f.text}» — {f.hint.split(' — ')[-1]}")
        return out

    def format(self) -> str:
        lines = [f"AI-стиль: {self.score}/100"]
        s = self.stats
        lines.append(
            f"слов {s['words']:.0f}, предложений {s['sentences']:.0f}, средняя длина {s['avg_len']:.1f}, "
            f"разброс длины (CV) {s['len_cv']:.2f}, отглаг. сущ. {s['nominal_per_100']:.1f}/100 слов"
        )
        for f in self.findings:
            lines.append(f"  [{f.code}] «{f.text}»: {f.hint}")
        return "\n".join(lines)


def sentences(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)]|#+)\s*", "", line).strip()
        if line:
            out.extend(s for s in SENT_SPLIT_RE.split(line) if WORD_RE.search(s))
    return out


def analyze(text: str) -> Report:
    prose = PLACEHOLDER_RE.sub(" ", text)
    findings: list[Finding] = []
    for p in PATTERNS:
        for m in p.regex.finditer(prose):
            frag = m.group(0).lstrip(".!? \n")
            findings.append(Finding(p.code, frag, p.hint, p.weight, m.start()))

    for m in EMOJI_RE.finditer(prose):
        findings.append(Finding("format", m.group(0), "эмодзи в техническом тексте — убрать", 1, m.start()))
    bolds = BOLD_RE.findall(prose)
    words = WORD_RE.findall(prose)
    n_words = max(len(words), 1)
    if len(bolds) > max(2, n_words // 80):
        findings.append(Finding("format", f"{len(bolds)} выделений жирным", "слишком много жирного", 1.5, 0))

    for m in GENITIVE_CHAIN_RE.finditer(prose):
        findings.append(Finding("academic", m.group(0), "цепочка существительных — разбить, заменить глаголом", 1.5, m.start()))

    sents = sentences(prose)
    lens = [len(WORD_RE.findall(s)) for s in sents]
    for s, n in zip(sents, lens):
        if n > LONG_SENTENCE:
            findings.append(Finding("rhythm", s[:50] + "…", f"длинное предложение ({n} слов) — разбить", 1.5,
                                    prose.find(s)))
    avg = statistics.mean(lens) if lens else 0.0
    cv = statistics.pstdev(lens) / avg if len(lens) > 1 and avg else 0.0
    if len(lens) >= 5 and cv < 0.35:
        findings.append(Finding("rhythm", f"CV={cv:.2f}", "предложения одинаковой длины — сделать ритм разнообразнее", 3, 0))

    nominal = len(NOMINAL_RE.findall(prose)) * 100 / n_words
    if n_words >= 40 and nominal > 7:
        findings.append(Finding("bureau", f"{nominal:.1f} на 100 слов", "много отглагольных существительных — заменить глаголами", 2, 0))
    reflexive = len(REFLEXIVE_RE.findall(prose)) * 100 / n_words
    connectors = sum(1 for f in findings if f.code == "connector")
    if connectors >= 3:
        findings.append(Finding("connector", f"{connectors} связок", "слишком много связок «кроме того/также»", 1.5, 0))

    findings.sort(key=lambda f: f.start)
    density = sum(f.weight for f in findings) * 100 / n_words
    score = round(100 * (1 - math.exp(-density / 8)))
    stats = {
        "words": len(words), "sentences": len(lens), "avg_len": avg, "len_cv": cv,
        "nominal_per_100": nominal, "reflexive_per_100": reflexive,
    }
    return Report(findings, stats, score)
