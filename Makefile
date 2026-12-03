# Использование:
#   make run FILE=example.txt              — переписать файл
#   make run TEXT="Стоит отметить, что…"   — переписать фрагмент
#   make clip                              — переписать текст из буфера обмена и положить результат обратно
#   make analyze FILE=… | TEXT="…"         — только найти признаки AI-стиля
#   make rules   FILE=… | TEXT="…"         — без модели, только правила
#   make diff    FILE=… | TEXT="…"         — показать изменения
# Параметры: MODEL=qwen2.5:14b  REPORT=1 (отчёт до/после)

PYTHON ?= python3
MODEL  ?= qwen2.5:14b
FILE   ?=
TEXT   ?=
REPORT ?=

export TEXT

ARGS := --model $(MODEL) $(if $(REPORT),--report)

# Источник текста: TEXT (фрагмент) важнее FILE.
SRC = { if [ -n "$$TEXT" ]; then printf '%s\n' "$$TEXT"; else cat "$(FILE)"; fi; }

.PHONY: run analyze rules diff clip test help check

help:
	@sed -n '1,9p' Makefile | sed 's/^# \{0,1\}//'

check:
	@if [ -z "$$TEXT" ] && [ -z "$(FILE)" ]; then echo 'Укажите FILE=путь или TEXT="фрагмент"' >&2; exit 1; fi
	@if [ -z "$$TEXT" ] && [ ! -f "$(FILE)" ]; then echo 'Файл не найден: $(FILE)' >&2; exit 1; fi

run: check
	@$(SRC) | $(PYTHON) -m humanizer $(ARGS)

analyze: check
	@$(SRC) | $(PYTHON) -m humanizer --analyze

rules: check
	@$(SRC) | $(PYTHON) -m humanizer --rules-only $(if $(REPORT),--report)

diff: check
	@$(SRC) | $(PYTHON) -m humanizer $(ARGS) --diff

clip:
	@pbpaste | $(PYTHON) -m humanizer $(ARGS) | tee /dev/stderr | pbcopy
	@printf '\n✓ результат скопирован в буфер обмена\n' >&2

test:
	$(PYTHON) -m unittest discover -s tests
