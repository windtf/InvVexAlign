# The whole project from a fresh checkout:
#
#   make setup       pinned Python packages in .venv, pinned Bitwuzla in .tools
#   make fixtures    rebuild the example binaries for both ISAs, and record how
#   make appendix    ask Bitwuzla the two memory checks from the brief
#   make test-fast   the quick tests, for everyday development. They never settle a condition for a release
#   make test        every test, including the brief's matrix T01 to T12, on all cores or on JOBS of them.
#                    This is the full gate for a release
#   make demo        the final demonstration, evidence in runs/
#   make report      run every case and rewrite docs/benchmark.md
#   make mutants     break one function bit by bit and rewrite docs/mutants.md
#   make proofs      prove both bit-flip pairs again and replace proofs/
#   make extras      install the package with one extra at a time, and do what that extra is for
#   make exceptions  ask the libraries, the processor and our code again wherever we do not follow a library
#   make review      run the tests for the findings of the review on the code before their repair and on today's
#
# Parity with the PLDI 2019 checker, see parity/README.md:
#
#   make parity-prepare   repeat the import and the builds, and validate every pinned input (needs Docker)
#   make parity-baseline  measure what is still pending of the authors' checker and of the old tool (hours)
#   make parity-case CASE=s000-gcc [VARIANT=wrong-lane]
#                         one comparison: prove it or refute it, and check the evidence
#   make parity-public    the twenty comparisons that anybody can try
#   make parity-paper     all 59, except those that this series has already settled
#   make parity-collect   add the runs of this machine to the ledger, and pack them
#   make parity-fetch     get the packed runs that were published in another branch
#   make parity-recheck   unpack every run that is on record, and check it afresh
#   make parity-report    write docs/parity.md and parity/report.json from the recorded runs
#
# SERIES=NAME names another series than the current one, and SERIES=trial is for runs that never
# count. ARGS=... goes to parity/candidate.py or parity/report.py, as in make parity-paper
# ARGS=--dry-run, which only lists what would run. ARGS='--at-once 4' judges four runs at a time.
# While you still change the code, use SERIES=trial. Do not freeze a full series for every edit.
#
# Needs Python 3.12 or later. Rebuilding the fixtures needs clang, lld and llvm
# (version 18). Running the AArch64 fixtures needs qemu-user, or an AArch64 host.

PYTHON ?= python3
JOBS ?= auto
VENV := .venv
BIN := $(VENV)/bin
READY := $(VENV)/ready

.PHONY: setup solver fixtures check-fixtures appendix lint test test-fast demo report mutants proofs extras exceptions review parity-prepare parity-baseline parity-case parity-public parity-paper parity-collect parity-fetch parity-recheck parity-report lock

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
	$(BIN)/python -m pytest -n $(JOBS) --dist loadgroup --junitxml=runs/tests.xml

test-fast: setup
	$(BIN)/python -m pytest -n $(JOBS) --dist loadgroup -m "not forensic and not instructions and not report and not slow"

demo: setup
	$(BIN)/python tools/demo.py

report: setup
	$(BIN)/python tools/benchmark.py

mutants: setup
	$(BIN)/python tools/mutants.py $(if $(OUT),--out $(OUT))

# tests/test_docs.py checks that the pages next to them still quote them correctly.
proofs: setup
	$(BIN)/aligncheck verify cases/bitflip-x86.toml --out proofs/bitflip-x86
	$(BIN)/aligncheck verify cases/bitflip-cross.toml --out proofs/bitflip-cross

# .venv has every package, so it would not notice an import that no extra declares.
extras: setup
	$(BIN)/python tools/extras.py

# docs/exceptions.md has the answers. WRITE=1 replaces them, and is for a new version of a library.
exceptions: setup
	$(BIN)/python tools/exceptions.py --account $(if $(WRITE),--write)
	$(BIN)/python tools/exceptions.py X56 $(if $(WRITE),--write)

# FINDING=R5 repeats one finding. Without it all of them run.
review: setup
	$(BIN)/python tools/review.py $(FINDING)

# Nothing here replaces a pinned file. Each step compares a fresh result with the committed one.
parity-prepare: setup
	$(BIN)/python parity/frozen.py
	$(BIN)/python parity/importer.py --check
	$(BIN)/python parity/rebuild.py --check
	$(BIN)/python parity/contracts.py --check
	$(BIN)/python parity/states.py --check
	$(BIN)/python parity/cases.py --check
	$(BIN)/python parity/transfer.py --check
	$(BIN)/python parity/manifest.py --check
	$(BIN)/python parity/erratum.py check
	$(BIN)/python -m pytest tests/test_parity_listing.py tests/test_parity_contracts.py tests/test_parity.py

# The old suite first. Then the authors' checker, which goes on where it stopped, one case at a time.
parity-baseline: setup
	$(BIN)/python parity/frozen.py
	$(BIN)/python tools/benchmark.py
	$(BIN)/python parity/suite.py
	$(BIN)/python parity/baseline.py --record
	$(BIN)/python parity/checker.py prepare
	$(BIN)/python parity/checker.py run --pending
	$(BIN)/python parity/checker.py collect

CHOSEN = $(if $(SERIES),--series $(SERIES)) $(ARGS)

# Every run starts cold and leaves its evidence in a new folder under .tools/parity/candidate.
parity-case: setup
	$(BIN)/python parity/candidate.py run $(or $(CASE),$(error say which one, as in make parity-case CASE=s000-gcc)) $(if $(VARIANT),--variant $(VARIANT)) $(CHOSEN)

parity-public: setup
	$(BIN)/python parity/candidate.py run --public $(CHOSEN)

parity-paper: setup
	$(BIN)/python parity/candidate.py run --paper --pending $(CHOSEN)

parity-collect: setup
	$(BIN)/python parity/candidate.py collect $(CHOSEN)

parity-fetch: setup
	$(BIN)/python parity/candidate.py fetch $(CHOSEN)

# Without SERIES, every series that has a run on record, and the current one.
parity-recheck: setup
	$(BIN)/python parity/frozen.py --inventories
	$(BIN)/python parity/series.py check
	$(BIN)/python parity/transfer.py --check
	$(BIN)/python parity/candidate.py check $(if $(SERIES),,--every) $(CHOSEN)

parity-report: setup
	$(BIN)/python parity/report.py $(ARGS)

# Choose new package versions. Review the difference before committing it.
lock:
	uv pip compile --quiet --universal --python-version 3.12 --generate-hashes --all-extras pyproject.toml --output-file requirements.lock
