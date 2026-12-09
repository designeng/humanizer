"""CLI: humanize [файл] [--rules-only] [--report] / humanize analyze [файл]."""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

from . import llm
from .detector import analyze
from .lang import detect
from .pipeline import humanize
from .protect import protect


def _read(path: str | None) -> str:
    if not path or path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="humanize", description="Делает AI-текст (русский или английский) естественнее.")
    ap.add_argument("file", nargs="?", help="входной файл (по умолчанию stdin)")
    ap.add_argument("--lang", choices=["auto", "ru", "en"], default="auto", help="язык текста (по умолчанию определяется сам)")
    ap.add_argument("--analyze", action="store_true", help="только показать найденные признаки")
    ap.add_argument("--rules-only", action="store_true", help="без LLM, только правила")
    ap.add_argument("--model", default=llm.DEFAULT_MODEL, help=f"модель Ollama (по умолчанию {llm.DEFAULT_MODEL})")
    ap.add_argument("--host", default=llm.DEFAULT_HOST)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--report", action="store_true", help="отчёт до/после в stderr")
    ap.add_argument("--diff", action="store_true", help="показать diff вместо текста")
    ap.add_argument("-o", "--output", help="записать результат в файл")
    args = ap.parse_args(argv)

    text = _read(args.file)

    if args.analyze:
        lang = detect(text) if args.lang == "auto" else args.lang
        print(analyze(protect(text).text, lang).format())
        return 0

    try:
        res = humanize(text, use_llm=not args.rules_only, model=args.model,
                       host=args.host, temperature=args.temperature, lang=args.lang)
    except llm.LLMError as e:
        print(f"Ошибка: {e}\nПодсказка: запустите `ollama serve` и `ollama pull {args.model}` "
              f"или используйте --rules-only.", file=sys.stderr)
        return 2

    if args.diff:
        sys.stdout.writelines(difflib.unified_diff(
            text.splitlines(keepends=True), res.text.splitlines(keepends=True), "до", "после"))
    elif args.output:
        Path(args.output).write_text(res.text, encoding="utf-8")
    else:
        sys.stdout.write(res.text)

    if args.report:
        print(f"\n--- ДО ---\n{res.before.format()}\n\n--- ПОСЛЕ ---\n{res.after.format()}", file=sys.stderr)
    for w in res.warnings:
        print(f"⚠ {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
