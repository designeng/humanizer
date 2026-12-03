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
            temperature: float = 0.6, timeout: float = 600, extra: str = "") -> str:
    user = text
    if hints:
        user = ("Что в этом тексте особенно выдаёт нейросеть:\n- " + "\n- ".join(hints[:25])
                + "\n\nТекст:\n" + text)
    if extra:
        user += "\n\n" + extra
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": EXAMPLE_IN},
        {"role": "assistant", "content": EXAMPLE_OUT},
        {"role": "user", "content": user},
    ]
    return _chat(messages, model, host, temperature, timeout)
