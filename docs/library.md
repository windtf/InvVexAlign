# Using InvVexAlign as a library

You can read two compiled functions, match points in their runs and find facts that hold each time the functions reach those points. The [worked example](../tests/integration/test_library.py) starts with two small functions in Python. It also shows how to compare four runs, two for each input.

## Install and import

In your project's `pyproject.toml`, add InvVexAlign to `project.dependencies`. Replace `<commit>` with the full Git commit ID you want to use.

```toml
[project]
dependencies = [
    "invexalign[lift,emulate] @ git+https://github.com/windtf/InvVexAlign@<commit>",
]
```

You can omit extras you do not use. Each name in the table starts under `invexalign`.

| Module or operation | Extra needed |
| --- | --- |
| `smt.*`, `model.*`, `proof.*`, `execution.engines`, `execution.confirm` | None |
| `alignment.*` | `lift` for NetworkX |
| `lifting.lift`, `run` | `lift` |
| Replay with Unicorn or native | `emulate` |

Import each name from the module that defines it, for example `from invexalign.alignment.refine import houdini`. The package files named `__init__.py` are empty. If a module defines `__all__`, only the names in that list are public. Elsewhere, names that start with an underscore are private and all other names are public.

Bitwuzla checks the formulas. Install it separately. Set `INVEXALIGN_BITWUZLA` to the executable or put it on `PATH`. Use `find_bitwuzla()` from `smt.solver` to locate it; by default it requires Bitwuzla 0.11.1 unless you pass `any_version=True`.

## Build a problem

A `Contract` states which inputs and memory the functions may use and what the caller can see. Use `model.isa.find("x86_64", "sysv")` to get the calling convention for an x86-64 System V function. The calling convention tells you where the function expects its arguments and leaves its results.

Use `lift` from `lifting.lift` to turn machine code into blocks of instructions and formulas. Give each function a `Party` with its label, calling convention and argument registers. Combine the two with `Problem(contract, left, right)`. All three classes come from `model.contract`. If you already have the settings for a [case](contracts.md) in a dictionary, `model.case.from_mapping(settings, folder)` checks them and resolves paths from `folder`.

**Give each image its own address.** By default, `lift()` loads both movable images at `IMAGE_BASES[0]`. Two functions that return addresses in their own images could then appear to agree. Pass the same contract to both calls and to `Problem`.

```python
from invexalign.lifting.lift import IMAGE_BASES, lift

reference = lift(ref_path, ref_name, ref_abi, base=IMAGE_BASES[0], contract=contract)
optimized = lift(opt_path, opt_name, opt_abi, base=IMAGE_BASES[1], contract=contract)
```

## Handle direct calls

For x86-64 System V code with a private stack, pass `calls=True` to `lift` or `lift_symbol`. Pass a handler that implements `model.machine.Calls` to each `Party` as `calls=handler`. By default the lifter refuses calls. You cannot save a function that contains a `Call` in a proof.

Each call has its own block. The lifter supports calls to the function itself and direct tail calls. A tail call jumps to another function that returns directly to the original caller. The lifter refuses tail calls when `before_return=True`. If an ordinary call is the last instruction, a return from that call leads to `!call-falls-off`. Within one caller, each called name must identify a single address.

Both methods receive the caller's registers and memory at the call. An ordinary call has already stored the return address at `rsp - 8`. A tail call has already read it from `rsp`. In both cases, `rsp` still holds the caller's stack pointer.

In `symbolic(runner, path, call, state)`, read `state.registers` and `state.memory`. Return a formula for each register in `call.results` and each memory region in `call.forgets`, keyed by name.

`call.frame` lists argument registers that may directly hold values derived from the caller's stack pointer. The lifter checks the usual integer argument registers, `r10`, and `ymm0` through `ymm7`. If `STACK in call.forgets`, the list may be incomplete. For example, the caller can pass a stack address in memory even when `call.frame` is empty. When `STACK` is not in `call.forgets`, the caller assumes the callee does not overwrite stack-passed arguments at or above the call's `rsp`.

In `concrete(call, number, registers, memory, layout)`, return `model.machine.CallResult(registers, writes)`. Calls in each run are numbered from zero. Supply an integer for each register in `call.results`. To leave memory unchanged, omit `writes`.

To change memory, supply a tuple of `(region, address, data)` entries in write order. Each `region` must appear in `call.forgets`. The bytes in `data` must fit in a writable range in `layout`. The run treats each region in `call.forgets` as uncertain, even if the handler wrote only a few bytes. The caller's `Trace.touches` excludes these writes.

## Collect runs

Use `plan_samples(problem, plan)` from `model.traces` to choose inputs. For each sample, call `observe(problem, sample, plan.limit)`. A `Pair` holds the two runs. `Trace.snapshots` shows the blocks in order and the state at each block. `Trace.touches` lists the address and size of each read and write by the lifted function.

**Check for missing samples.** If the contract excludes a sample, `observe` can return `None` without a warning. The default `TestPlan(residues=(0, 4))` tries addresses with remainders 0 and 4 when divided by 8. If a buffer needs alignment of 8 bytes or more, use `TestPlan(residues=(0,))`. Stop if no pairs remain.

**Check both returns.** A fault or a return to the wrong address can leave `Pair.finished` true. For the search, keep only pairs with `pair.left.status == pair.right.status == RETURNED`. Import `RETURNED` from `model.machine`. Check faults separately if they matter to your claim.

## Match runs and learn facts

Split the pairs by `pair.sample.split`. The search builds graphs from `TRAINING` pairs and checks them against `HELD_OUT` pairs. Each node marks a pair of locations. Each edge describes how both functions move between nodes. Keep candidates with `candidate.usable`.

By default, `alignment.search.candidates` tries matches that require equal public memory, the memory visible to the caller. To skip these matches, pass `heap=False`. A condition you supply through `given` keeps its own `heap` setting.

To try matches that ignore public memory first, share one dictionary between searches on the same runs with the same or larger limits. This reuses the rankings and graphs. The second search can return a graph you have already tried.

```python
from itertools import chain

from invexalign.alignment.search import candidates

memory = {}
runs = problem, training, held_out, limits
first = candidates(*runs, memory=memory, heap=False)
second = candidates(*runs, memory=memory)
seen = set()
for candidate in chain(first, second):
    if candidate.usable and candidate.graph.edges not in seen:
        seen.add(candidate.graph.edges)
        try_graph(candidate)
```

In `alignment.learn`, call `states_at_nodes(graph, candidate.explored, labels)` with the two party labels in order. At each inner node, pass its states to `candidate_facts(problem, vocabulary, graph, node, states)`. Each `Fact` is a guess about what holds every time the runs reach the node.

With `Vocabulary(problem, pairs, data=False)`, the guesses skip public memory equality, nearby memory contents and individual parts of vector registers. They still cover counters, distances between addresses and private stack slots. A branch condition can still mention public memory. You can filter the guesses or add facts such as `problem.heaps_equal()`.

## Check which facts hold

An invariant is a fact that holds on entry to a node and stays true on each return to it. The Houdini algorithm assumes the current guesses, then drops any that it cannot confirm after an edge. It repeats until the set stops changing.

For the usual two runs, call `alignment.refine.refine(problem, graph, guesses, solver, budget, jobs)`. For your own rules, call `houdini(graph, guesses, under, solver, budget, jobs)` from the same module. Once per round, `under` receives the current invariants and returns an object that implements `Transitions`. Worker threads share this object. Its methods must not change shared state in a way that affects answers.

| Method | What it returns |
| --- | --- |
| `known(node)` | Assumptions and current facts at the node |
| `along(edge)` | Conditions for both functions to take the edge |
| `after(edge)` | A mapping from variable names to formulas for their values after the edge |

The surviving facts are candidates for a proof. Check all final claims separately, including whether the graph covers every allowed run. For four runs, also prove that `x` and `y` cannot take different edges from the same node.

**Keep the two inputs independent.** For four runs, use one graph for the reference and optimized functions on input `x` and a second copy of the formulas for input `y`. Party labels do not change input names such as `N`. If both copies use `N`, the solver can only compare equal lengths. Use `smt.terms.substitute` to rename every variable in the second copy except `model.contract.WITNESS`, the address used to show that two memories differ. Rename variables in assumptions, edge conditions, updates and facts. Rename the keys of `after` too. Add equalities only for values that the claim requires to agree.

## Check what a run reveals

To change only the data, use `dataclasses.replace(sample, contents=new_contents)`. Keeping the seed preserves the initial values of unspecified registers and stack bytes. Call `replay_on(engines, binaries)(problem, sample)` from `execution.engines` once for each input. Unicorn checks memory accesses against the lifted run and records a digest of all accesses. The native engine does not report addresses. Neither engine checks the order of blocks.

**Check division instructions separately.** On x86, `Visit.hazards` describes possible faults. For unsigned `div`, the fault condition omits the low half of the dividend. With a constant divisor, the condition can disappear. If your claim covers instructions whose running time can depend on their operands, scan `Block.instructions` and report `UNKNOWN` when you find one whose operands you cannot check.
