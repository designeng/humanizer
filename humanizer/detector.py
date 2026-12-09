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


PATTERNS_RU: list[Pattern] = [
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

PATTERNS_EN: list[Pattern] = [
    # Filler
    _p("filler", r"\b(?:it(?:'s| is) (?:worth|important|crucial|essential|vital|key) (?:noting|to note|to mention|to remember|to understand|to keep in mind)"
       r"|it should be (?:noted|mentioned|emphasized)|(?:please )?note that|needless to say|it goes without saying)\b(?: that)?",
       "filler opener — delete", 2),
    _p("filler", r"\bin today(?:'s|’s) (?:fast-paced |digital |modern |ever-changing )*(?:world|landscape|era|age)\b", "«in today's world» — delete", 2),
    _p("filler", r"\blet(?:'s|’s) (?:dive|delve|explore|take a (?:closer )?look|break (?:it|this) down)\b", "«let's dive in» — start with the point", 1.5),
    _p("filler", r"\b(?:in conclusion|in summary|to sum up|to summarize|all in all|in a nutshell)\b", "template wrap-up", 1.5),
    # Bureaucratic / inflated
    _p("bureau", r"\b(?:utili[sz]\w*|leverag\w*|facilitat\w*|commenc\w*)\b", "«utilize/leverage/facilitate» — use, take, help, start", 1.5),
    _p("bureau", r"\b(?:in order to|due to the fact that|owing to the fact that|in the event that|at this point in time|"
       r"at the present time|for the purpose of|with regard to|with respect to|prior to|subsequent to|in the process of)\b",
       "wordy phrase — simplify (to, because, if, now, about, before, after)", 1.5),
    _p("bureau", r"\b(?:has|have|had) the (?:ability|capability|capacity) to\b|\b(?:is|are) able to\b", "«has the ability to» — «can»", 1),
    _p("bureau", r"\ba (?:number|variety|multitude|plethora) of\b", "«a number of» — «several», «many», or the exact number", 1),
    _p("bureau", r"\b(?:serves|serve|acts|act|stands|stand) as (?:a|an|the)\b", "«serves as» — «is»", 1.5),
    _p("bureau", r"\b(?:boasts?|features|offers) (?:a|an)\b", "«boasts a» — «has»", 1),
    # Academic
    _p("academic", r"\bin the (?:context|realm|domain|world) of\b", "«in the context of» — «in», «for»", 1.5),
    _p("academic", r"\b(?:delve|delves|delving|tapestry|testament|multifaceted|intricate|nuanced|holistic|paramount|pivotal)\b", "typical LLM word — use a plain one", 2),
    _p("academic", r"\b(?:is|are|was|were|been|being) (?:often |commonly |widely )?(?:[a-z]+ed|built|made|done|seen|run|used|given|shown|written)\s+by\b",
       "passive voice — name the actor", 0.7),
    # Hype
    _p("hype", r"\bplays? an? (?:crucial|key|pivotal|vital|significant|important|critical|essential) role\b", "«plays a crucial role» — cliché", 2),
    _p("hype", r"\ba wide (?:range|array|variety|spectrum) of\b", "«a wide range of» — be specific", 2),
    _p("hype", r"\b(?:powerful|robust|seamless(?:ly)?|cutting-edge|game-chang\w*|revolutioni[sz]\w*|revolutionary|comprehensive|"
       r"state-of-the-art|best-in-class|world-class|elegant|effortless(?:ly)?|unparalleled|groundbreaking|transformative)\b",
       "promotional adjective — a fact instead of a judgement", 1.5),
    _p("hype", r"\b(?:unlock|empower|streamline|supercharge|elevate|harness)\w*\b", "marketing verb — say what actually happens", 1.5),
    _p("hype", r"\bnot (?:just|only|merely) [^.!?\n]{1,60}?[,;—–-]\s*(?:but|it(?:'s|’s| is))\b", "«not just X, but Y» construction", 2),
    _p("hype", r"\b(?:flexible|reliable|efficient|scalable|user-friendly|easy-to-use|lightweight)\b", "evaluative adjective — needs a fact", 0.5),
    # Connectors
    _p("connector", r"(?:^|[.!?]\s+)(?:moreover|furthermore|additionally|in addition|besides|also|that said|"
       r"on top of that|what(?:'s|’s) more),?(?=\s)", "sentence-opening connector — usually redundant", 0.7),
    # Chatbot tails
    _p("chatbot", r"\b(?:i hope (?:this|that|it) helps|hope this helps|let me know if|feel free to|don(?:'|’)t hesitate to|"
       r"great question|happy (?:coding|to help)|as an ai\b|certainly!|absolutely!|good luck with)", "chatbot tail — delete", 3),
]

PATTERNS = {"ru": PATTERNS_RU, "en": PATTERNS_EN}

EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅]")
BOLD_RE = re.compile(r"\*\*[^*\n]+\*\*")
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё][\w-]*")
NOMINAL_EN_RE = re.compile(r"\b[a-z]{4,}(?:tion|sion|ment|ness|ance|ence)s?\b", I)
EMDASH_RE = re.compile(r"—|(?<=\w) -- ")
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


def analyze(text: str, lang: str = "ru") -> Report:
    prose = PLACEHOLDER_RE.sub(" ", text)
    findings: list[Finding] = []
    for p in PATTERNS[lang]:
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

    if lang == "ru":
        for m in GENITIVE_CHAIN_RE.finditer(prose):
            findings.append(Finding("academic", m.group(0), "цепочка существительных — разбить, заменить глаголом", 1.5, m.start()))
    else:
        dashes = len(EMDASH_RE.findall(prose)) * 100 / n_words
        if n_words >= 40 and dashes > 1.2:
            findings.append(Finding("format", f"{dashes:.1f} em dashes per 100 words", "too many em dashes — use commas, periods, parentheses", 2, 0))

    sents = sentences(prose)
    lens = [len(WORD_RE.findall(s)) for s in sents]
    for s, n in zip(sents, lens):
        if n > LONG_SENTENCE:
            findings.append(Finding("rhythm", s[:50] + "…", (f"длинное предложение ({n} слов) — разбить" if lang == "ru" else f"long sentence ({n} words) — split"), 1.5,
                                    prose.find(s)))
    avg = statistics.mean(lens) if lens else 0.0
    cv = statistics.pstdev(lens) / avg if len(lens) > 1 and avg else 0.0
    if len(lens) >= 5 and cv < 0.35:
        findings.append(Finding("rhythm", f"CV={cv:.2f}", ("предложения одинаковой длины — сделать ритм разнообразнее" if lang == "ru" else "uniform sentence length — vary the rhythm"), 3, 0))

    nominal_re, nominal_limit = (NOMINAL_RE, 7) if lang == "ru" else (NOMINAL_EN_RE, 9)
    nominal = len(nominal_re.findall(prose)) * 100 / n_words
    if n_words >= 40 and nominal > nominal_limit:
        findings.append(Finding("bureau", f"{nominal:.1f} на 100 слов", ("много отглагольных существительных — заменить глаголами" if lang == "ru" else "many nominalizations — use verbs"), 2, 0))
    reflexive = len(REFLEXIVE_RE.findall(prose)) * 100 / n_words if lang == "ru" else 0.0
    connectors = sum(1 for f in findings if f.code == "connector")
    if connectors >= 3:
        findings.append(Finding("connector", f"{connectors} connectors", "слишком много связок «кроме того/также»" if lang == "ru" else "too many connectors (moreover/additionally)", 1.5, 0))

    findings.sort(key=lambda f: f.start)
    density = sum(f.weight for f in findings) * 100 / n_words
    score = round(100 * (1 - math.exp(-density / 8)))
    stats = {
        "words": len(words), "sentences": len(lens), "avg_len": avg, "len_cv": cv,
        "nominal_per_100": nominal, "reflexive_per_100": reflexive,
    }
    return Report(findings, stats, score)
