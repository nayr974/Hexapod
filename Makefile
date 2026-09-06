# Hexapod, task 07 Part C.
#
# Four targets, and each does only what task 07 actually did on this box.
# Nothing here starts an engine, downloads a model, or touches the system
# Python: `uv` owns the environment (CLAUDE.md, "Rules for the GX10 session").

# uv lives in ~/.local/bin on gx10-1 and is not always on a non-login PATH.
UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
UNIT_DIR ?= $(HOME)/.config/systemd/user

# Task 09 Part A. The three robot targets are stdlib-only scripts, so they run
# on the box's python3 and do not need `uv sync` to have happened -- a deploy
# has to work before and after the workspace is built.
#   DRY=1     pass --dry-run: print every command, run none.
#   YES=1     pass --yes: skip the confirmation before writing the robot's .env.
#   ARGS=...  anything else (--full-install, --skip-coral, ...; see --help).
# RRROBOT_SSH_KEY is the GX10 key authorised for pollen@10.0.0.43 (task 09,
# "Ryan's parts"); the script's own default (~/.ssh/reachy_robot) is not on
# this box.
PY ?= python3
DEPLOY_DIR := body/deploy
export RRROBOT_SSH_KEY ?= $(HOME)/.ssh/id_ed25519
ROBOT_FLAGS := $(if $(DRY),--dry-run,) $(if $(YES),--yes,) $(ARGS)

.DEFAULT_GOAL := help
.PHONY: help test lint models-check models-check-full units-install \
        robot-pull-env robot-deploy robot-rollback robot-build-wheel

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

# --- task 09 Part A: the robot ----------------------------------------------

robot-pull-env:  ## scp the robot's live .env into body/env (read-only on the Pi)
	$(PY) $(DEPLOY_DIR)/robot_env.py $(if $(DRY),--dry-run,) $(ARGS)

robot-deploy:  ## build + deploy the Pi app, then write the merged .env (DRY=1 first)
	$(PY) $(DEPLOY_DIR)/robot_deploy.py $(ROBOT_FLAGS)

robot-rollback:  ## reinstall the previous wheel and restore the previous .env
	$(PY) $(DEPLOY_DIR)/robot_rollback.py $(ROBOT_FLAGS)

robot-build-wheel:  ## uv build the Pi wheel into body/env/wheels; robot untouched
	$(PY) $(DEPLOY_DIR)/robot_deploy.py --build-only $(if $(DRY),--dry-run,) $(ARGS)
