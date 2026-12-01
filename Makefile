# Prefer a virtual environment on the native Linux filesystem: imports from a WSL
# /mnt mount are several times slower. See docs/development_environment.md.
NATIVE_VENV := $(HOME)/.venvs/capsprom/bin/python
PYTHON ?= $(if $(wildcard $(NATIVE_VENV)),$(NATIVE_VENV),.venv/bin/python)
PYTEST_WORKERS ?= auto
# Run tests in parallel only where pytest-xdist is installed.
PYTEST_PARALLEL = $(shell $(PYTHON) -c "import xdist" 2>/dev/null && echo "-n $(PYTEST_WORKERS)")

.PHONY: install-dev lint test test-fast check check-fast check-remote status status-snapshot replication-plan replication-resume replication-summary baseline-consolidation

install-dev:
	$(PYTHON) -m pip install -r requirements/dev.txt -r requirements/models-classical.txt
	$(PYTHON) -m pip install --no-deps --no-build-isolation -e .

lint:
	$(PYTHON) -m ruff check src tests scripts

test:
	$(PYTHON) -m pytest -q $(PYTEST_PARALLEL)

test-fast:
	$(PYTHON) -m pytest -q $(PYTEST_PARALLEL) -m "not slow"

check: lint test

check-fast: lint test-fast

# Same checks on a remote host (default bioserver04) against the local working tree.
check-remote:
	bash scripts/check_remote.sh

status:
	$(PYTHON) -m capsprom status

status-snapshot:
	$(PYTHON) -m capsprom status --write manifests/current_status.json

replication-plan:
	$(PYTHON) scripts/run_xgboost_replication.py

replication-resume:
	$(PYTHON) scripts/run_xgboost_replication.py --execute

replication-summary:
	$(PYTHON) scripts/summarize_xgboost_replication.py

baseline-consolidation:
	$(PYTHON) scripts/consolidate_active_baselines.py
