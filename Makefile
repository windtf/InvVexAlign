# The whole project from a fresh checkout:
#
#   make setup       pinned Python packages in .venv, pinned Bitwuzla in .tools
#   make fixtures    rebuild the example binaries for both ISAs, and record how
#   make appendix    ask Bitwuzla the two memory checks from the brief
#   make test        every test, including the brief's matrix T01 to T12
#   make demo        the final demonstration, evidence in runs/
#   make report      run every case and rewrite docs/benchmark.md
#   make mutants     break one function bit by bit and rewrite docs/mutants.md
#   make proofs      prove both bit-flip pairs again and replace proofs/
#
# Parity with the PLDI 2019 checker, see parity/README.md:
#
#   make parity-prepare   rebuild the reference binaries and validate the manifest (needs Docker)
#   make parity-report    write docs/parity.md from the recorded runs
#
# Needs Python 3.12 or later. Rebuilding the fixtures needs clang, lld and llvm
# (version 18). Running the AArch64 fixtures needs qemu-user, or an AArch64 host.

PYTHON ?= python3
VENV := .venv
BIN := $(VENV)/bin
READY := $(VENV)/ready

.PHONY: setup solver fixtures check-fixtures appendix lint test demo report mutants proofs parity-prepare parity-report lock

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
	@test "$$(.tools/bitwuzla/bin/bitwuzla smt/memory-step.smt2)" = unsat
	@test "$$(.tools/bitwuzla/bin/bitwuzla smt/memory-step-mutant.smt2)" = sat
	@echo "appendix A: unsat for the correct step, sat for the wrong mask"

lint: $(READY)
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .

test: setup
	$(BIN)/python -m pytest

demo: setup
	$(BIN)/python tools/demo.py

report: setup
	$(BIN)/python tools/benchmark.py

mutants: setup
	$(BIN)/python tools/mutants.py

# tests/test_docs.py checks that the pages next to them still quote them correctly.
proofs: setup
	$(BIN)/aligncheck verify cases/bitflip-x86.toml --out proofs/bitflip-x86
	$(BIN)/aligncheck verify cases/bitflip-cross.toml --out proofs/bitflip-cross

parity-prepare:
	$(PYTHON) parity/rebuild.py --check
	$(PYTHON) parity/manifest.py --check

parity-report:
	$(PYTHON) parity/report.py

# Choose new package versions. Review the difference before committing it.
lock:
	uv pip compile --quiet --universal --python-version 3.12 --generate-hashes --all-extras pyproject.toml --output-file requirements.lock
