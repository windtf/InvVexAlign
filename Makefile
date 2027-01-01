PYTHON ?= python3
JOBS ?= auto
VENV := .venv
BIN := $(VENV)/bin
READY := $(VENV)/ready

.PHONY: setup solver fixtures check-fixtures appendix lint test test-fast benchmarks-smoke benchmarks exceptions lock

setup: $(READY) solver

$(READY): requirements.lock pyproject.toml
	@$(PYTHON) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else "setup: Python 3.12 or later is needed")'
	$(PYTHON) -m venv $(VENV)
	$(BIN)/python -m pip install --quiet --disable-pip-version-check --require-hashes --requirement requirements.lock
	$(BIN)/python -m pip install --quiet --disable-pip-version-check --no-deps --no-build-isolation --editable .
	@touch $@

solver:
	@$(PYTHON) tools/get_bitwuzla.py

fixtures:
	$(PYTHON) fixtures/build.py
	$(PYTHON) tools/bind_cases.py

check-fixtures:
	$(PYTHON) fixtures/build.py --check
	$(PYTHON) tools/bind_cases.py --check

# Appendix A of the brief: the correct step is unsat, the wrong mask is sat.
appendix: solver
	@test "$$(.tools/bitwuzla/bin/bitwuzla tests/data/memory-step.smt2)" = unsat
	@test "$$(.tools/bitwuzla/bin/bitwuzla tests/data/memory-step-mutant.smt2)" = sat
	@echo "appendix A: unsat for the correct step, sat for the wrong mask"

lint: $(READY)
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .

test: setup
	$(BIN)/python -m pytest -n $(JOBS) --dist loadgroup --junitxml=runs/tests.xml

test-fast: setup
	$(BIN)/python -m pytest -n $(JOBS) --dist loadgroup -m "not slow and not instructions"

benchmarks-smoke: setup
	$(BIN)/python benchmarks/run.py --smoke

benchmarks: setup
	$(BIN)/python benchmarks/run.py

# docs/exceptions.md has the answers. WRITE=1 replaces them, and is for a new version of a library.
exceptions: setup
	$(BIN)/python tools/exceptions.py --account $(if $(WRITE),--write)
	$(BIN)/python tools/exceptions.py X56 $(if $(WRITE),--write)

# Choose new package versions. Review the difference before committing it.
lock:
	uv pip compile --quiet --universal --python-version 3.12 --generate-hashes --all-extras pyproject.toml --output-file requirements.lock
