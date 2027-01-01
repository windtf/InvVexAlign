import ast
import importlib.metadata
import re
import subprocess
import sys
import tomllib
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "invexalign"
ALLOWED = {
    "smt": set(),
    "model": {"smt"},
    "execution": {"model", "smt"},
    "proof": {"execution", "model", "smt"},
    "alignment": {"proof", "execution", "model", "smt"},
    "lifting": {"model", "smt"},
}


def test_the_checker_loads_neither_the_search_nor_any_package():
    show = "import sys, invexalign.cli, invexalign.proof.recheck; print(*sys.modules)"
    done = subprocess.run([sys.executable, "-P", "-S", "-c", show], cwd=ROOT, env={"PYTHONPATH": "src"}, capture_output=True, text=True, check=True)
    loaded = set(done.stdout.split())
    optional = {"angr", "pyvex", "archinfo", "capstone", "unicorn", "networkx", "elftools", "claripy", "z3"}
    assert not optional.intersection(name.partition(".")[0] for name in loaded)
    assert {name.removeprefix("invexalign.") for name in loaded if name.startswith("invexalign.")} == {
        "cli",
        *"execution execution.confirm execution.engines execution.native".split(),
        *"model model.case model.contract model.graph model.isa model.machine model.registers model.traces".split(),
        *"proof proof.aliasing proof.bundle proof.outcome proof.recheck proof.replay proof.rules".split(),
        *"smt smt.floats smt.smtlib smt.solver smt.terms".split(),
    }


def imports(path):
    package = ".".join(path.parent.relative_to(PACKAGE.parent).parts)
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            source = resolve_name("." * node.level + (node.module or ""), package)
            yield from (f"{source}.{alias.name}" for alias in node.names)


def distributions(requirements):
    return {re.split(r"[=<>!~;\[ ]", line)[0].lower() for line in requirements}


def optional_dependencies():
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["optional-dependencies"]
    lift = distributions(extras["lift"])
    if "angr" in lift:
        lift.update(distributions(importlib.metadata.requires("angr") or []))
    emulate = distributions(extras["emulate"])
    return {"alignment": lift, "lifting": lift, "execution": emulate, "run": lift, "lifting.instructions": lift & emulate}


def test_each_part_declares_the_packages_that_it_loads():
    dependencies = optional_dependencies()
    initializers = {PACKAGE / "__init__.py", *(PACKAGE / name / "__init__.py" for name in ALLOWED)}
    assert set(PACKAGE.rglob("__init__.py")) == initializers
    modules = {".".join(p.relative_to(PACKAGE.parent).with_suffix("").parts): p for p in PACKAGE.rglob("*.py")}
    graph = TopologicalSorter()
    for module, path in modules.items():
        if path.name == "__init__.py":
            assert not path.read_bytes(), path
            continue
        local = module.removeprefix("invexalign.")
        layer = local.partition(".")[0]
        allowed = dependencies.get(local, dependencies.get(layer, set()))
        for name in imports(path):
            root, _, imported = name.partition(".")
            if root == "invexalign":
                target = imported.partition(".")[0]
                if layer not in {"cli", "run"}:
                    assert target == layer or target in ALLOWED[layer], (module, name)
                graph.add(module, name if name in modules else name.rpartition(".")[0])
            elif root not in sys.stdlib_module_names:
                distribution = "pyelftools" if root == "elftools" else root
                assert distribution in allowed, (module, name)
    graph.prepare()
