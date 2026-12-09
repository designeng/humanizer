"""Переписывание через локальную модель в Ollama (HTTP API, без зависимостей)."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

DEFAULT_MODEL = os.environ.get("HUMANIZER_MODEL", "qwen2.5:14b")
DEFAULT_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

SYSTEM_PROMPT = """Ты — опытный технический редактор. Тебе дают русский технический текст, \
написанный нейросетью. Перепиши его так, как написал бы живой инженер для коллег: \
ясно, по делу, без канцелярита и рекламы.

Правила:
- Сохрани весь смысл и все факты. Ничего не добавляй от себя, не выдумывай примеры и цифры.
- Не используй длинное тире «—», только короткое «–».
- Метки вида ⟦0⟧, ⟦1⟧ — это код и ссылки. Оставь каждую метку ровно один раз, на своём месте, без изменений.
- Термины, названия технологий, команды, числа и единицы измерения не меняй. Английские термины \
(например, Runtime Evaluation, runtime exceptions) оставляй по-английски, не переводи.
- Авторские термины (например, «контур», «пайплайн») не заменяй синонимами.
- Не выбрасывай пункты перечислений и смысловые детали, даже если они кажутся второстепенными. \
Сокращай только воду.
- Не меняй лицо повествования: если в оригинале нет «мы», не добавляй его.
- Убирай воду: «стоит отметить», «важно понимать», «в современном мире», «таким образом», \
«давайте рассмотрим», вежливые хвосты в конце.
- Канцелярит заменяй простыми словами: «является» → тире или глагол, «осуществлять» → «делать», \
«данный» → «этот», «производить настройку» → «настраивать». Глаголы лучше отглагольных существительных, \
действительный залог лучше страдательного.
- Рекламные оценки («мощный», «гибкий», «широкий спектр возможностей», «играет ключевую роль») \
убирай или заменяй конкретикой, которая уже есть в тексте.
- Чередуй короткие и длинные предложения. Не начинай подряд несколько предложений одинаково.
- Не злоупотребляй списками и жирным шрифтом. Если список из коротких пунктов читается лучше \
связным абзацем — сделай абзац. Структуру заголовков сохрани.
- Пиши на правильном русском, со стандартной типографикой.
- Текст не должен стать заметно длиннее исходного; обычно он становится короче.

Ответь только переписанным текстом, без пояснений и без вступления."""

EXAMPLE_IN = """Стоит отметить, что Redis является мощным и гибким инструментом, который \
играет ключевую роль в современной веб-разработке. Данная технология позволяет эффективно \
осуществлять кэширование данных, что существенно повышает производительность приложений. \
Кроме того, Redis обладает широким спектром возможностей. Надеюсь, эта информация была полезной!"""

EXAMPLE_OUT = """Redis в веб-разработке чаще всего берут для кэширования, и приложения \
от этого заметно ускоряются. Умеет он и многое другое."""


SYSTEM_PROMPT_EN = """You are an experienced technical editor. You are given an English technical text \
written by an AI. Rewrite it the way a human engineer would write for colleagues: \
clear, direct, no corporate fluff or marketing.

Rules:
- Keep all meaning and facts. Add nothing of your own; do not invent examples or numbers.
- Markers like ⟦0⟧, ⟦1⟧ stand for code and links. Keep each marker exactly once, in place, unchanged.
- Do not change terms, product names, commands, numbers or units. Do not translate anything.
- Do not drop list items or meaningful details, even minor ones. Cut only filler.
- Keep the narrator's person: do not add "we" or "I" if the original has none.
- Remove filler: "it's worth noting that", "it is important to understand", "in today's world", \
"let's dive in", "in conclusion", polite chatbot tails ("I hope this helps", "feel free to ask").
- Replace inflated words with plain ones: "utilize/leverage" → "use", "facilitate" → "help", \
"in order to" → "to", "due to the fact that" → "because", "serves as" → "is", "boasts" → "has". \
Prefer active voice and verbs over nominalizations.
- Drop hype ("powerful", "robust", "seamless", "plays a crucial role", "a wide range of") or replace it \
with the concrete fact already present in the text. Avoid LLM tells: "delve", "tapestry", "landscape", \
"unlock", "elevate", "not just X, but Y".
- Vary sentence length: mix short and long. Do not start several sentences the same way. \
Never use the long em dash (—); use the short en dash (–), a comma or parentheses instead.
- Do not overuse lists or bold. If a list of short items reads better as a paragraph, make it a paragraph. \
Keep the heading structure.
- Use correct, natural English. The text must not get noticeably longer; usually it gets shorter.

Reply with the rewritten text only, no explanations, no preamble."""

EXAMPLE_IN_EN = """It's worth noting that Redis is a powerful and flexible tool that plays a crucial role \
in modern web development. This technology allows developers to effectively leverage caching in order to \
significantly improve application performance. Moreover, Redis boasts a wide range of features. \
I hope this helps!"""

EXAMPLE_OUT_EN = """Redis is mostly used for caching in web apps, and it makes them noticeably faster. \
It does plenty of other things too."""

PROMPTS = {
    "ru": (SYSTEM_PROMPT, EXAMPLE_IN, EXAMPLE_OUT, "Что в этом тексте особенно выдаёт нейросеть:", "Текст:"),
    "en": (SYSTEM_PROMPT_EN, EXAMPLE_IN_EN, EXAMPLE_OUT_EN, "What in this text especially gives away an AI:", "Text:"),
}


class LLMError(RuntimeError):
    pass


def _chat(messages: list[dict], model: str, host: str, temperature: float, timeout: float) -> str:
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature, "num_ctx": 8192},
    }).encode()
    req = urllib.request.Request(f"{host.rstrip('/')}/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        raise LLMError(f"Ollama вернул {e.code}: {e.read().decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise LLMError(f"Ollama недоступен по адресу {host}: {e.reason}") from e
    content = data.get("message", {}).get("content", "")
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S)  # модели с рассуждениями
    return content.strip()


def rewrite(text: str, hints: list[str], *, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST,
            temperature: float = 0.6, timeout: float = 600, extra: str = "", lang: str = "ru") -> str:
    system, ex_in, ex_out, hint_title, text_title = PROMPTS[lang]
    user = text
    if hints:
        user = (hint_title + "\n- " + "\n- ".join(hints[:25]) + "\n\n" + text_title + "\n" + text)
    if extra:
        user += "\n\n" + extra
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": ex_in},
        {"role": "assistant", "content": ex_out},
        {"role": "user", "content": user},
    ]
    return _chat(messages, model, host, temperature, timeout)
