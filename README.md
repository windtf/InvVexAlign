# invexalign

`aligncheck` takes two compiled functions and a contract, and proves that the functions do the same thing for every input the contract allows. It reads machine code, for x86-64 and for AArch64, and it can compare one with the other.

When there is no proof, it says which of two things happened. Either it has an input on which the functions differ, or it does not know, and tells you why. A doubt never becomes a yes.

The method comes from [*Semantic Program Alignment for Equivalence Checking*](https://theory.stanford.edu/~aiken/publications/papers/pldi19.pdf) (Churchill, Padon, Sharma and Aiken, PLDI 2019). angr reads the machine code. Bitwuzla does the proving. How this tool fares on the paper's own 59 comparisons is on [a page of its own](docs/parity.md).

## An example

These two functions both invert every bit of an array. The first takes one word per round. The second takes an odd first word if there is one, and then two words per round.

```c
void flip_words(uint32_t *a, uint32_t n) {
    for (uint32_t i = 0; i < n; i++)
        a[i] = ~a[i];
}

void flip_pairs(uint32_t *a, uint32_t n) {
    if (n % 2 == 1) { *a = ~*a; a++; n--; }
    while (n > 0) { store64(a, ~load64(a)); a += 2; n -= 2; }
}
```

Compile the first for x86-64 and the second for AArch64. Do they agree?

```console
$ aligncheck verify cases/bitflip-cross.toml --out runs/cross
  ran 112 tests on both functions
  trying L.rdi + 4*L.rcx = R.x0 and public memory is equal
EQUIVALENT: all 89 obligations hold
termination: proved
evidence: runs/cross (4.0 s)
```

They do, for all 2³² lengths and at every address where such a buffer fits. The case file names the functions, their argument registers and the buffer. It does not say that two rounds of one loop match one round of the other. The tool saw that in its own test runs, and then proved that it always holds.

## Set up

You need Linux on x86-64 and Python 3.12 or later. The example binaries are in the repository, so a compiler is optional.

```bash
make setup      # Python packages in .venv and Bitwuzla in .tools, each pinned by its hash
make fixtures   # rebuild the example binaries; they come out byte for byte the same
make test       # every test
```

`make fixtures` needs clang, lld and llvm, version 18. The tests also run AArch64 code in QEMU. On Ubuntu 24.04, `sudo apt install clang-18 lld-18 llvm-18 qemu-user` gives you all of these.

Now put the command on your path and try it:

```bash
source .venv/bin/activate

aligncheck verify cases/bitflip-x86.toml --out runs/x86
aligncheck verify cases/bitflip-cross.toml --solver bitwuzla --out runs/cross
aligncheck verify cases/wrong-mask.toml --out runs/mutant
aligncheck recheck runs/cross --solver bitwuzla --case cases/bitflip-cross.toml
aligncheck replay runs/mutant/counterexample.json
aligncheck explain runs/cross
```

`make demo` runs the whole story in half a minute: both proofs, the loop edge explained, a mismatch replayed, a proof that fails for lack of coverage, and a recheck without angr. `make report` runs every case and rewrites the [benchmark](docs/benchmark.md). `make mutants` tries to fool the tool, bit by bit, and [keeps the score](docs/mutants.md). `make proofs` makes the two proofs in [`proofs/`](proofs) again.

The package on its own needs nothing but Python, and with Bitwuzla it can check a saved proof. Each thing more that it can do is an extra: `lift` reads binaries, `emulate` replays counterexamples, `parity` reads the paper's artifact, and `dev` runs the tests. `make extras` installs each one alone, from the locked packages, and has it do its work.

## What the answers mean

| Verdict | It means | Exit status |
| --- | --- | ---: |
| `EQUIVALENT` | For every input that the contract allows, if either function returns, so does the other, and the caller sees the same result. | 0 |
| `DIFFERENT` | Here is an input on which both functions return, and their results differ. Both ran on it from their entry, and an emulator that does not share the lifter saw the same. | 1 |
| `UNKNOWN` | Neither. The reason names the gap, such as a query that ran out of time or an unsupported instruction together with an input that reaches it. | 2 |

Exit status 3 means that there is no verdict at all, because the case file is wrong or the solver is missing.

The *result* is the return value, if the contract has one, and every byte of memory that both functions share. A proof also shows that both functions obey their calling convention: they return to their caller, restore the stack pointer and the callee-saved registers, and stay inside the memory they are given and their own stack frame.

Whether the functions return at all is a separate claim with its own line, `termination`. It has to be separate. Two functions that both loop forever are equivalent under the first claim.

## How it works

1. **Lift.** angr's VEX engine runs each basic block once, from a state in which every register is a symbol. The result is a list of what the block loads, stores and jumps to, as formulas over those symbols. angr would normally pick concrete values for a symbolic address, and lose executions that way. So the tool puts its own memory in the place of angr's, and addresses stay formulas.
2. **Test.** Both functions run on the same inputs, usually 112, each in its own memory. If the results differ, that settles it.
3. **Align.** The tool looks for an equation such as `L.rdi + 4*L.rcx = R.x0` that singles out matching moments in the two runs. Matching moments become the nodes of a graph, and the paths between them its edges. The graph must also describe test runs that were held back. For loops inside loops, each pair of loops can have an equation of its own, and an inner loop that only one function has becomes part of the paths.
4. **Guess.** At each node it collects what held in all test runs: linear equations, orderings, parity, equal memory, and for vectors which lanes agree. Guesses that do not survive the next step are dropped.
5. **Prove.** The test runs have done their work and are forgotten. Every claim becomes a question of the form "is there a state in which this goes wrong?", in one SMT-LIB file, for one fresh Bitwuzla process.
6. **Learn from failure.** If a question has an answer, the tool looks for an input that leads there from function entry, and runs it. Either the functions differ, or the test runs had missed something and step 3 starts again with one run more. If there is no such input, it tries the next equation.
7. **Try harder.** Every step has a limit, such as the number of graphs to try or the time for a question. If a limit kept something from being tried, the tool goes on with limits five times as large. By default it does so once. `--steps N` allows more, and `--within SECONDS` says when to begin no further attempt.

The proof is an induction over the graph. These are its parts:

| Obligation | It shows that |
| --- | --- |
| entry | some input satisfies the contract, and so do the kinds of input that the case lists |
| exits | the known exits of each block cover every case |
| safety | every load and store stays inside the buffer or the stack frame |
| coverage | two paths that no edge describes cannot happen together |
| preservation | an edge that starts from the facts at its source ends with the facts at its target |
| frame | an edge changes no byte outside the buffer |
| output | when both functions return, the caller sees the same |
| rank | a count falls on every round, so the loops end |

The graph itself has to pass a few checks that need no solver. The most important ones are that an edge leaves the start of both functions, or the proof would be about no run at all, and that no loop of the graph leaves one function standing still, or the induction would prove nothing about it. Also, every path must exist in the control flow.

Two annotated proofs walk through all of this with the real files: [x86-64 against x86-64](proofs/bitflip-x86.md), and [x86-64 against AArch64](proofs/bitflip-cross.md).

## The evidence

Each run leaves a folder that others can check.

| File | What is in it |
| --- | --- |
| `result.json` | verdict, reason, claims, assumptions, versions, times and counts, and for each step of the search what it was allowed, what it did, and why it stopped |
| `case.json`, `functions/` | the contract, both binaries, and what the lifter made of each block |
| `traces/` | every test run, training and held-out apart |
| `alignment.json`, `alignment.svg` | the graph, its conditions, the trace rows behind each edge, and the alignments that were tried |
| `invariants.json` | the facts at each node, and what was dropped and why |
| `obligations/` | one `.smt2` file per question, and an index with purpose, expected answer, actual answer and time, and the checks on the graph |
| `counterexample.json` | for `DIFFERENT`, the input, both outputs, the first byte that differs, and what each engine saw the functions load and store |
| `fault.json` | an input on which a fault stops one function and not the other, or each with another signal. This is no difference, because there are no two results, but [it rules out a proof](docs/contracts.md#faults) |
| `unconfirmed-1.json` | another input on which the lifted functions differ, and why nobody has confirmed it. There can be several, or none |
| `manifest.json` | a SHA-256 of every file above |

A long run may be stopped halfway. With `--journal FILE` it writes down every question and every answer of the solver, and the same command goes on from there. Such a file only helps to find a proof. Before the tool gives a verdict, the solver has to answer every question of the proof itself, and if it contradicts the file, the run stops. No recheck uses the file at all.

There are two ways to check a folder again, and they show different things.

`aligncheck recheck FOLDER` needs Python's standard library and Bitwuzla, but neither angr nor Z3. It refuses missing, altered or extra files, and it takes nothing that the folder says about its own proof on trust. From the saved block semantics, contract, graph and facts it works out which questions there have to be, what each one is for, and which answer it needs. The folder must say exactly the same. Then Bitwuzla gets every question again, and the claims have to follow from the answers that it gives now. The report keeps two counts apart: how many questions got the answer on record, and how many obligations hold. So it shows that *the saved graph and facts prove the claim about the saved semantics*. It cannot show that those semantics are what the binary does.

`aligncheck recheck FOLDER --regenerate` also lifts the binaries again, compares, and works out the questions from the fresh result. So it shows that *today's lifter still produces the saved semantics*. An earlier version of the lifter began more blocks, and its evidence still counts. But if today's lifter refuses an instruction, no evidence can hide that by beginning a block somewhere else.

A difference needs a run of each program that has nothing to do with the lifter. Unicorn does that by default, and with `--native` this processor does it too. Code with AVX needs `--native`, because Unicorn does not know it. Where the manual leaves a value to the processor, such as the estimate of `rcpps`, or the upper half of a register if `bsfl` finds no bit, the lifted code has to make one up, and an emulator may make up the same one. So nobody can confirm a difference that comes of such a value, and the tool tries other inputs first. The record of a run lists every load and store in order, with address and size. Unicorn reports them by itself. For the processor, the tool runs the function once more, one instruction at a time. Capstone says which places in memory each instruction uses, and the debug registers of the processor confirm the first and the last byte of each access, its direction, and that the bytes around it were left alone. If the lifted code loads or stores anything else, the difference is not confirmed. If there is no such list, for instance because QEMU ran the code, the evidence says that this is still open.

The runs on the processor also have to agree with each other. If a function returns one thing at full speed and another thing while it is watched, or if the debug registers contradict the list, then one of these observations is wrong, and nobody knows which. That is a *conflict*, and it blocks this input for good. No other engine can make up for it, and neither can another try that goes better. A different input may still show that the functions differ. Then the verdict names that one, and the input with the conflict stays in the evidence, where every recheck mentions it.

A folder names its own question. A flawless proof of an easier one, say for short buffers only, passes both checks. `--case FILE` holds the folder against a case file of yours: the same binaries, functions, arguments and contract. `--report FILE` writes down what the check found, as JSON, with the digests of the folder, the case file and the solver.

Neither shows that the lifter is right. No check that uses the lifter can. For that there is outside evidence: the tests run 6,631 small functions, with every form of every accepted instruction among them, both as lifted and in the Unicorn emulator, and compare all registers, all memory and the order of all accesses. Where Unicorn is no judge, as with AVX and floating point on x86-64, the processor itself is. It also lists the loads and stores of all 3,765 functions for x86-64, and they are those of the lifted code. That is testing, not proof.

[Libraries](docs/reuse.md) read the machine code, and sometimes they are wrong. [Another page](docs/exceptions.md) has every place where the lifter does not follow one, with an example that anybody can run again.

The same emulator has judged the tool as a whole. `make mutants` flips each bit of the machine code of `flip_pairs` in turn and asks for a verdict. Of the 744 mutants, the tool proved 72 equivalent and 137 different, and the emulator [agreed every time](docs/mutants.md). The others ended in `UNKNOWN`. Only nine of those still work, and each of the nine has an instruction that the lifter refuses.

`--second-solver z3` asks every final question a second time. A contradiction blocks the verdict. Z3's answers never count towards a proof.

## Write your own case

This is a complete case, [`cases/minimal.toml`](cases/minimal.toml):

```toml
# The smallest valid case: two functions, and what goes in and comes out.
schema = 1
name = "minimal"

[left]
binary = "../fixtures/build/x86_64/mix.so"
sha256 = "dd63a474b2cd1342150fce47271b15d0e5fc5e8a7e53a000e563fe7e50b1de52"
symbol = "mix_xor"
isa = "x86_64"
abi = "sysv"
arguments = { X = "edi", Y = "esi" }

[right]
binary = "../fixtures/build/x86_64/mix.so"
sha256 = "dd63a474b2cd1342150fce47271b15d0e5fc5e8a7e53a000e563fe7e50b1de52"
symbol = "mix_add"
isa = "x86_64"
abi = "sysv"
arguments = { X = "edi", Y = "esi" }

[contract]
inputs = { X = 32, Y = 32 }
returns = 32
```

[`cases/bitflip-cross.toml`](cases/bitflip-cross.toml) adds a buffer and a second ISA (`isa = "aarch64"`, `abi = "aapcs64"`). With `schema = 2` there can be more memory than one buffer, as in [`parity/cases/s000-gcc.toml`](parity/cases/s000-gcc.toml), where five arrays lie at fixed addresses. The rest is optional:

| Setting | Meaning | Default |
| --- | --- | --- |
| `contract.inputs` | names and widths of the logical inputs | required |
| `contract.returns` | width of the return value in bits | no return value |
| `contract.results` | with schema 2, any number of results in any registers or flags. [docs/contracts.md](docs/contracts.md) explains this and the rarer settings, such as those of a historical contract | none |
| `contract.buffer` | `base`, `count`, `stride`, `align`, `access` (`"read-write"` or `"read-only"`), `observable` | no buffer |
| `contract.regions` | with schema 2, any number of further buffers. Each has a `name`, and may have a fixed `address` in place of a `base` | none |
| `contract.separate` | with schema 2, `true` if no two regions overlap, or a list of the pairs that do not | any may overlap |
| `contract.profile` | with schema 2, what the claim takes for granted: `"strict"`, or `"historical"` for the rules of the PLDI 2019 checker. See [`contract.py`](src/invexalign/contract.py) | `"strict"` |
| `contract.assume` | further conditions on the inputs, as SMT-LIB terms with a name | none |
| `contract.ensure` | with schema 2, [conditions on what both functions leave behind](docs/contracts.md#conditions-at-the-end), for results that are related but not equal | none |
| `contract.must_admit` | inputs that the contract must allow, so that it does not promise more than you meant | none |
| `contract.stack` | bytes of stack that each function may use | 4096 |
| `tests` | `training`, `held_out` and `blind` lengths, `residues` of the address modulo 8, `patterns`, `samples`, `values`, `states`, `seed`, `limit` | see [`traces.py`](src/invexalign/traces.py) |
| `search` | the first limits `candidates`, `predicates`, `choices`, `edges`, `path` and `rounds`, then `steps`, `seconds` and `learn_from_failures`, and `predicate` to help with an alignment | see [`search.py`](src/invexalign/search.py) |
| `solver` | `timeout_ms` and `memory_mb` per question, `search_timeout_ms` | 60000, 4096, 20000 |
| `memory` | `mode = "bounded"` lists addresses instead of proving, to debug the lifter | `"symbolic"` |

A contract must leave something to compare: a return value, or memory that the functions may write and the caller sees. Without it, any two functions would do. If the only such memory has a length that is an input, the proof has to show that some input leaves a byte in it. An input that leaves none is still part of the proof.

The contract says what is proved. The last four tables only say how hard to try. They can turn an answer into `UNKNOWN`, and nothing else.

A misspelt setting is an error. [`cases/invalid.toml`](cases/invalid.toml) shows why: it says `alignment` where it should say `align`, and if that were ignored, the proof would be about a different contract than the one you read.

## Limits

**What it accepts**

- ELF files that a linker has made: shared libraries and executable programs. An object file has no addresses yet, so link it first, for example with `ld.lld -shared -o code.so code.o`. [Raw machine code](docs/contracts.md#programs-in-other-files) becomes such a file with two more lines.
- Leaf functions that work on integers, on vectors (SSE, AVX, AVX2 and NEON) and on floating-point numbers (SSE, AVX and FMA). They may use any number of memory regions and their own stack frame. No calls, system calls, indirect jumps, atomics, AVX-512 or x87, and on AArch64 no division and no floating-point arithmetic.
- 633 instruction names on x86-64 and 237 on AArch64, in 2,625 and 1,824 forms, listed in [`forms.py`](src/invexalign/forms.py). Anything else is refused. A refused instruction only matters if it can be reached.
- Code that tests a flag which the instruction set leaves undefined, or which the caller left behind, is refused.
- Floating-point arithmetic is not looked into. Two functions agree if they do the same operations on the same numbers. The tool knows two laws. A sum or a product does not depend on the order of its two operands, unless both are NaNs. And taking a number away is the same as adding it with the other sign, unless it is a NaN.
- Constants can be read from the binary, also through an index, if they lie in a part that nothing may write. Other fixed addresses need a region in the contract, unless its profile is `"historical"`.
- An alignment needs equations of the form `a*x - b*y = k`, one for the whole graph or one for each pair of loops, and the facts must be linear, orderings, or what the contract says about the rest of a region. Loops that match in some other way end in `UNKNOWN`, unless the contract leaves so few different runs that the tool can list them all.

**What a proof assumes**

- The contract, that each image is loaded at the address in the evidence, and that the processor has the features named there, such as AVX2.
- That valid memory can be read and written without a fault, that nobody else touches it, and that code does not change.
- That the lifted semantics are right, and so are Bitwuzla and the 18,000 lines of Python here.

**What a proof leaves out**

- Timing, page faults and other side channels.
- Whether the functions are *correct*. Two functions with the same bug are equivalent. The bit-flip fixtures are also compared with an independent reference for that reason.

## Tests

`make test` covers the twelve rows of the test matrix in the brief that this project was built from. `make appendix` asks Bitwuzla the two memory checks that come with it.

| Row | Subject | Where |
| --- | --- | --- |
| T01 | return values, and one wrong bit | `cases/mix-*`, `tests/test_matrix.py` |
| T02 | the bit-flip fixtures against an oracle, natively and in QEMU | `tests/test_fixtures.py` |
| T03 | the paper's trace of length five, then the real binaries | `tests/test_alignment.py`, `tests/test_matrix.py` |
| T04 | symbolic addresses, overlap, guarded stores, forks | `cases/step-*`, `cases/overlap-*`, `cases/guarded-store-*`, `tests/test_semantics.py`, `tests/test_instructions.py` |
| T05 | 256 and 257 addresses | `cases/poke-*`, `tests/test_bounded.py` |
| T06 | both bit-flip proofs, and the same with one side compiled for size | `cases/bitflip-*`, `tests/test_matrix.py` |
| T07 | half flipped, first word skipped | `cases/wrong-mask*`, `cases/skip-odd*` |
| T08 | missing edge, edge without progress | `cases/even-only*`, `tests/test_matrix.py`, `tests/test_proof.py` |
| T09 | timeout, unsupported code, lost successor, empty contract, stray store | `cases/too-little-time.toml`, `cases/rare-syscall*`, `cases/empty-contract.toml`, `cases/past-the-end*`, `tests/test_matrix.py` |
| T10 | a fact that fails only out of reach, altered evidence | `tests/test_matrix.py`, `tests/test_bundle.py` |
| T11 | recheck without angr or Z3, bad queries, solvers that disagree | `tests/test_bundle.py`, `tests/test_solver.py`, the `recheck` job in CI |
| T12 | widths, signs, extensions, large lengths, wrapping buffers | `tests/test_semantics.py`, `tests/test_terms.py`, `tests/test_smtlib.py`, `tests/test_contract.py` |

## Sources

This project was written against these exact revisions.

- The paper, and its [artifact](https://github.com/bchurchill/pldi19-equivalence-checker/tree/2e7707be99c10828970f1d96c2bcbb058936cbdc) at `2e7707be`: how traces are collected, matched and turned into a graph, and the proof checks.
- angr, PyVEX, archinfo, CLE and Claripy 10.0.10, Capstone 5.0.9 and Unicorn 2.1.4, from PyPI. [`requirements.lock`](requirements.lock) has the hashes. The [source of angr](https://github.com/angr/angr/tree/09205a63d49296d095ef9dfa09bc668650d59a2d) was read at `09205a63`.
- [Bitwuzla 0.11.1](https://github.com/bitwuzla/bitwuzla/releases/tag/0.11.1), the static Linux build. [`tools/get_bitwuzla.py`](tools/get_bitwuzla.py) has its hash. Its [source](https://github.com/bitwuzla/bitwuzla/tree/6a42ec66190b5482a0361a4ef072a84e066f1e5b) was read at `6a42ec66`.
- The [System V AMD64](https://gitlab.com/x86-psABIs/x86-64-ABI) and [AAPCS64](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst) calling conventions.
