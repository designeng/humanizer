"""Безопасные правки без модели: убираем воду и канцелярит там, где грамматика не ломается."""

from __future__ import annotations

import re
from typing import Callable

I = re.I | re.U

# Вводные фразы в начале предложения — удаляем, следующую букву делаем заглавной.
_INTRO = re.compile(
    r"(?P<pre>^|(?<=[.!?…])\s+|(?<=\n))(?P<intro>"
    r"(?:стоит|важно|следует|необходимо|нужно)\s+(?:отметить|подчеркнуть|упомянуть|понимать|помнить),?\s+что,?\s+"
    r"|как (?:уже )?было (?:сказано|упомянуто|отмечено)(?: выше| ранее)?,\s+"
    r"|(?:нельзя не отметить|не секрет|само собой разумеется),?\s+что,?\s+"
    r"|в (?:современном|сегодняшнем) (?:цифровом )?мире,?\s+"
    r"|(?:кроме того|более того|помимо этого|при этом),\s+"
    r")(?P<next>\w|⟦)",
    I | re.M,
)

# Предложения-хвосты чат-бота — удаляем целиком.
_CHATBOT_SENT = re.compile(
    r"[^.!?\n]*\b(?:надеюсь,? (?:это|эта информация|данная информация)[^.!?\n]*помо\w+"
    r"|если у вас (?:возникнут|остались|есть)(?: какие-либо)? вопросы"
    r"|не стесняйтесь|удачи в)\b[^.!?\n]*[.!?]+\s*",
    I,
)

_DANNYJ = {
    "данный": "этот", "данная": "эта", "данное": "это", "данные": "эти", "данного": "этого",
    "данной": "этой", "данному": "этому", "данным": "этим", "данными": "этими", "данных": "этих",
    "данную": "эту", "данном": "этом",
}

# (шаблон, замена) — замена может быть строкой или функцией от match
_REPLACEMENTS: list[tuple[re.Pattern, str | Callable[[re.Match], str]]] = [
    (re.compile(r"\bв данный момент\b", I), "сейчас"),
    (re.compile(r"\bна сегодняшний день\b", I), "сегодня"),
    (re.compile(r"\bв настоящее время\b", I), "сейчас"),
    (re.compile(r"\bв (?:том )?случае,? если\b", I), "если"),
    (re.compile(r"(?<=\w),?\s+для того,? чтобы\b", I), " , чтобы"),
    (re.compile(r"\bдля того,? чтобы\b", I), "чтобы"),
    (re.compile(r"(?<=\w),?\s+в связи с тем,? что\b", I), " , потому что"),
    (re.compile(r"\bв связи с тем,? что\b", I), "потому что"),
    (re.compile(r"(?<=\w),?\s+ввиду того,? что\b", I), " , так как"),
    (re.compile(r"\bввиду того,? что\b", I), "так как"),
    (re.compile(r"\bпри помощи\b", I), "с помощью"),
    (re.compile(r"\bв процессе работы\b", I), "во время работы"),
    (re.compile(r"\bв процессе эксплуатации\b", I), "при эксплуатации"),
    (re.compile(r"\bнепосредственно (?=в |во |при |на )", I), ""),
    (re.compile(r"\bимеет возможность\b", I), "может"),
    (re.compile(r"\bимеют возможность\b", I), "могут"),
    # «данные» как существительное (data) не трогаем: меняем только перед словом,
    # которое выглядит как существительное/прилагательное, и не после предлога «о/в/на».
    (re.compile(r"\b(данн(?:ый|ая|ое|ого|ой|ому|ую|ом))\b(?=\s+[а-яё])", I),
     lambda m: _DANNYJ[m.group(1).lower()]),
    (re.compile(r"\bосуществля", I), "выполня"),
    (re.compile(r"\bосуществи", I), "выполни"),
    (re.compile(r"\bосуществлен", I), "выполнен"),
]

_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅️]\\s?")


def _keep_case(src: str, repl: str) -> str:
    if src[:1].isupper():
        return repl[:1].upper() + repl[1:]
    return repl


def _apply(pattern: re.Pattern, repl, text: str) -> str:
    def sub(m: re.Match) -> str:
        r = repl(m) if callable(repl) else repl
        if r.startswith(" "):  # замена «съедает» пробел перед словом (является → тире)
            return r
        return _keep_case(m.group(0), r)
    return pattern.sub(sub, text)


def typography(text: str) -> str:
    text = re.sub(r"(?<=[\wа-яё)»])\s+[-–]\s+(?=[\wа-яё(«])", " — ", text, flags=I)  # дефис как тире
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" +([,.;:!?])", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def apply_rules(text: str) -> str:
    text = _CHATBOT_SENT.sub("", text)
    text = _EMOJI.sub("", text)
    text = _INTRO.sub(lambda m: m.group("pre") + m.group("next").upper(), text)
    for pat, repl in _REPLACEMENTS:
        text = _apply(pat, repl, text)
    text = typography(text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip() + "\n"
