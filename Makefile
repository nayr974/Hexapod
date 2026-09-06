# Hexapod, task 07 Part C.
#
# Four targets, and each does only what task 07 actually did on this box.
# Nothing here starts an engine, downloads a model, or touches the system
# Python: `uv` owns the environment (CLAUDE.md, "Rules for the GX10 session").

# uv lives in ~/.local/bin on gx10-1 and is not always on a non-login PATH.
UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
UNIT_DIR ?= $(HOME)/.config/systemd/user

.DEFAULT_GOAL := help
.PHONY: help test lint models-check models-check-full units-install

help:  ## this list
	@echo "Hexapod make targets:"
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) \
	    | sed 's/:.*## /\t/' | awk -F'\t' '{printf "  %-18s %s\n", $$1, $$2}'

test:  ## uv run pytest (the tests/ tree)
	$(UV) run pytest

lint:  ## uv run ruff check .
	$(UV) run ruff check .

models-check:  ## deploy/check-models.sh -- every model file present, right size
	deploy/check-models.sh

models-check-full:  ## ... and re-hash all 35.4 GiB (~25 s)
	deploy/check-models.sh --full

# Part A of task 07 installs and debugs the units by hand. This target is the
# mechanical copy only: it does NOT enable, start, or edit anything, and it
# does not run `loginctl enable-linger`. Read each unit's header before you
# start it -- the start order is tier-a, tier-b, tts, each gated on the
# previous one's /health (deploy/models.md).
units-install:  ## copy deploy/*.service to ~/.config/systemd/user and daemon-reload
	mkdir -p $(UNIT_DIR)
	cp -v deploy/*.service $(UNIT_DIR)/
	systemctl --user daemon-reload
	@echo "Units copied to $(UNIT_DIR). Nothing was enabled or started."
