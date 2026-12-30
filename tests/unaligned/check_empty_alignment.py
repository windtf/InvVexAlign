"""Regression for InvVexAlign #2 b49470e3 and #4 68883db1.

Run from the repository root with the pinned Bitwuzla installed.

    PYTHONPATH=src python3 -S /path/to/check_empty_alignment.py

To repeat the reviewer's diagnostic with system libz3.so.4, append
--diagnostic-z3. This checks saved x86 semantics with an external case.
It does not lift binaries, run the benchmark suite or grant release credit.
Every generated bundle lives in a temporary directory.
"""

import argparse
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from invexalign import bundle
from invexalign.case import from_mapping
from invexalign.graph import Edge, graph_checks, make_graph
from invexalign.machine import Function
from invexalign.outcome import EQUIVALENT, Checked, Proof, Settings
from invexalign.recheck import recheck
from invexalign.rules import Rules
from invexalign.solver import Budget, find_bitwuzla

FIXTURE = Path("tests/accepted_once/relabelled-x86")


# Diagnostic adapter from the maintainer's first review, for these fixed queries.
def diagnostic_solver():
    import ctypes as ct
    from invexalign.solver import Answer

    lib = ct.CDLL("libz3.so.4")
    ptr, string = ct.c_void_p, ct.c_char_p
    for name, args, result in [
        ("mk_config", [], ptr), ("mk_context", [ptr], ptr),
        ("eval_smtlib2_string", [ptr, string], string),
        ("del_context", [ptr], None), ("del_config", [ptr], None),
    ]:
        method = getattr(lib, "Z3_" + name)
        method.argtypes, method.restype = args, result

    class DiagnosticZ3:
        name, version, options = "z3", "local diagnostic", ()

        def run_text(self, text, budget):
            config = lib.Z3_mk_config()
            ctx = lib.Z3_mk_context(config)
            lib.Z3_del_config(config)
            try:
                result = lib.Z3_eval_smtlib2_string(ctx, text.encode()).decode().strip()
                assert result in ("sat", "unsat"), result
                return Answer(result, 0.0)
            finally:
                lib.Z3_del_context(ctx)

    return DiagnosticZ3()


def read_file(name):
    return json.loads((FIXTURE / name).read_text())


def check_case(solver, *, same=False, empty=False):
    source = read_file("case.json")
    if same:
        source["right"] = source["left"]
    case = from_mapping(source, FIXTURE)
    sides = ("left", "left" if same else "right")
    functions = [
        Function.from_json(read_file(f"functions/{side}.json"), getattr(case, side).abi.registers)
        for side in sides
    ]
    problem = case.problem(*functions)
    alignment = {"nodes": {}, "edges": []} if empty else read_file("alignment.json")
    graph = make_graph(Edge(tuple(e["left"]), tuple(e["right"])) for e in alignment["edges"])
    checks = graph_checks(graph, *functions)
    errors = [reason for reasons in checks.values() for reason in reasons]
    if bool(errors) != empty:
        raise RuntimeError(f"Unexpected structural check result {errors!r}")

    # Use the project's rules and genuine solver answers throughout.
    checked = []
    for obligation in Rules(problem, graph, {}).all():
        text = obligation.text()
        answer = solver.run_text(text, Budget())
        if answer.status not in ("sat", "unsat"):
            raise RuntimeError(f"{obligation.id} was inconclusive ({answer.status})")
        checked.append(Checked(obligation, text, answer))
    if not same and not empty and not any(c.obligation.kind == "output" and not c.holds for c in checked):
        raise RuntimeError("The one-bit mutation did not reach a failing output obligation")

    # Represent an empty alignment as the bundle format for a run without an attempt.
    # The verifier must refuse an equivalence claim attached to that record.
    proof = Proof(graph, [], {} if empty else checks, checked, problem.contract.profile)
    result = {
        "schema": bundle.SCHEMA,
        "verdict": EQUIVALENT,
        "claims": bundle.claimed(EQUIVALENT, proof, problem.contract),
        "counters": bundle.sizes(proof, {}),
        **bundle.subject(case, problem),
    }
    result["claims"][0]["status"] = "proved"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bundle._save(root / "case.json", source)
        for side, function in zip(("left", "right"), functions, strict=True):
            bundle._save(root / f"functions/{side}.json", function.to_json())
        bundle._save(root / "alignment.json", alignment)
        bundle._save(root / "invariants.json", {"nodes": {}, "ranks": []})
        run = SimpleNamespace(settings=Settings(solver), attempt=proof)
        bundle._obligations(root / "obligations", checked, run)
        bundle._save(root / "result.json", result)
        bundle._save(root / "manifest.json", bundle.manifest(root, case))
        report = recheck(root, solver, jobs=1, case=case)
    print(f"same={same} empty={empty} structural_errors={errors} queries={report.queries} "
          f"accepted={report.accepted} claims={report.shown} problems={report.problems}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostic-z3", action="store_true")
    args = parser.parse_args()
    solver = diagnostic_solver() if args.diagnostic_z3 else find_bitwuzla()
    print(solver.name, solver.version)
    equal = check_case(solver, same=True)
    unequal = check_case(solver)
    missing = check_case(solver, empty=True)
    if not equal.accepted or unequal.accepted or not any("output" in s for s in unequal.problems):
        raise SystemExit("Control failed. Inspect the equal and unequal complete graphs.")
    if missing.accepted:
        raise SystemExit("FAIL. The checker accepted unequal outputs with no alignment edges.")
    if not any("graph" in s or "alignment" in s for s in missing.problems):
        raise SystemExit("Inconclusive. The rejection did not identify the missing graph.")
    print("PASS. Controls worked and recheck rejected the empty alignment.")


if __name__ == "__main__":
    main()
