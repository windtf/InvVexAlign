# What comes from libraries, and what we keep

This project proves things about pairs of programs. That part is its own work. Reading files,
decoding instructions, modelling processors and deciding formulas are not, so libraries do them.
This page goes through each such responsibility: what did it before, what does it now, what was
deleted, and why anything of the kind is still here.

One rule explains most of what stayed. A saved proof has to be checkable by somebody who has
Python, the Bitwuzla program and nothing else. That check builds every obligation again from the
saved semantics. So whatever it needs has to exist here, whether or not a library has it too. The
modules that it loads are listed in `tests/test_loops.py`, and that test fails if one more joins them.

`tests/test_libraries.py` breaks each library where the product calls it, and then uses the
product through its command line. The failure has to come out as a failure. That is how we know
that no older code takes over quietly.

Sometimes a library is wrong, or has nothing to say. [Another page](exceptions.md) lists every place
where we do not follow one, 60 of them, with the smallest example, the answer of an independent
judge, and what has to change in the library before our own way can go. Numbers such as X07 stand
for its rows, here and in the code.

## The rows of section 5.1

### ELF files

| | |
| --- | --- |
| Before | Handwritten offsets in `engines.segments` (13 lines) and `manifest.symbols` (16 lines). |
| Now | pyelftools 0.33 in `image.py`, for replays and for the benchmark manifest. CLE 10.0.10, inside angr, for the image that the lifter sees. |
| Called from | `engines.program`, `parity/manifest.py`, `parity/rebuild.py`. |
| Deleted | Both parsers. No other module may import pyelftools or unpack an ELF table, and a test looks for that. |
| Still ours | `image.py`, 188 lines: segments with their permissions, the zeros after the contents, the relocations that a loader applies to a movable image, and refusals of overlapping segments or a file that is too short. |
| Look again when | pyelftools puts a file into memory, as a loader does. CLE does, but it is the lifter's own reader, and the point of a replay is not to rely on that. |
| Clean recheck | Not loaded. |
| Tests | `test_parity_listing.py`, `test_libraries.py`, `test_machine.py`. |

Before a replay, the bytes of the function in pyelftools' image are compared with those that angr
lifted. If the two readers of the file disagree, there is no replay and so no `DIFFERENT`.

### Decoding, and the comparison with the archived listings

| | |
| --- | --- |
| Before | `parity/listing.py` compared the text that `objdump` printed (135 lines), and accepted constants with the same low byte. |
| Now | Capstone 5.0.9 with operand details, in `decoding.py`. The code of a function comes from the file each time. |
| Called from | `parity/manifest.py`, and `tracing.py` for the loads and stores of a native run. The lifter reaches Capstone through angr. |
| Deleted | The textual comparison. |
| Still ours | The grammar of the authors' notation, and the rules for what counts as the same instruction. |
| Clean recheck | Not loaded. |
| Tests | P01 to P06 in `test_parity_listing.py`. |

Capstone names a few operands wrongly, or leaves them out (X21 to X40). The corrections are in tables
of `instructions.py`, and VEX has to agree with the result: an instruction whose VEX code touches a
register that Capstone does not mention is refused. One correction came from the processor: Capstone
calls `stmxcsr` a load, and the debug registers saw it store.

### Registers

| | |
| --- | --- |
| Before | Names, widths and aliases written by hand in `isa.py`, and offsets taken from angr in passing. |
| Now | `registers.py`, written by `tools/registers.py` from archinfo 10.0.10. |
| Called from | `isa.py`, and through it the lifter, the machine model, contracts, traces, saved files and replays. |
| Deleted | The handwritten alias tables. |
| Still ours | Eight corrections in `tools/registers.py`: names such as `spl` that archinfo lacks, names such as `sih` that no processor has, and `sp` for its `xsp` (X50, X51). Calling conventions are ours too. |
| Look again when | archinfo changes one of the eight. The tool then stops and says which. |
| Clean recheck | Reads the generated table, which is why it is a file and not a call. |
| Tests | `test_libraries.py`: the table is what archinfo says today, and metadata that lost or moved a register does not get in. |

Each time a binary is opened, the table is compared with the running lifter (`lift.check_registers`).

### What instructions do

| | |
| --- | --- |
| Before | A list of accepted instructions, and scalar VEX operations by angr. |
| Now | PyVEX 10.0.10 translates, and angr's VEX engine executes with Claripy. The 342 integer operations on vectors have angr's meaning. So do its functions for flags, for `pmaddwd` and for rotations through the carry flag. |
| Called from | `lift.py`, `semantics.py`. |
| Deleted | 186 lines that gave the same meaning to vector operations a second time. They live on in `tests/lanes.py`, where a solver proves each of the 342 equal to angr's. |
| Still ours | `operations.py`, 368 lines, for two groups of operations below. `undecoded.py`, 107 lines, for three instructions that VEX cannot decode (X01 to X03). In `semantics.py`, 750 lines, the corrections of single instructions (X04 to X20), and the memory plugin and the engine, which keep symbolic addresses and all exits (X47 to X49), and which section 5.3 of the contract leaves to us. |
| Look again when | One of these rows says so. |
| Clean recheck | Not loaded. It starts from the saved semantics. |
| Tests | `test_operations.py`, and `test_instructions.py`, which runs every accepted form at least 100 times next to a processor or an emulator. |

Two groups of operations cannot come from angr. `test_operations.py` checks that there is a meaning
for exactly those that an accepted instruction needs, and for no other.

* **Operations on integers that angr does not know**, 39 of them (X41): averages, reversals, shifts with a count for each lane, narrowing, and counts of ones and of equal leading bits. One function that VEX calls belongs here too (X42).
* **Operations on floating-point numbers**, 82 of them. angr does not know 11 (X46). The others it has, but not in a form that a proof can use. It rounds to the nearest number even if the processor's control register asks for another direction (X43). It turns a NaN's sign around in a subtraction (X44). It converts a number that is too large to 0, where an x86 processor gives `0x80000000` (X45). And it knows only one NaN, while programs can store and compare the bits of any.

When angr gains such an operation, or gets it right, a test fails, and ours can go. Before the last
review there were 233, since `operations.py` also had the relatives of those that are needed.

### Graphs

| | |
| --- | --- |
| Before | A search from every node for the loops of a function, a handwritten search for cycles, and one for strongly connected components. |
| Now | NetworkX 3.7 in `loops.py`, for everything that looks for a proof. The checker finds a cycle with `graphlib` from the standard library. |
| Called from | `learn.py`, `search.py`, `refine.py`, `graph.py`. |
| Deleted | The search from every node, and the handwritten search for a cycle. |
| Still ours | `components` in `graph.py`, 25 lines, so that the clean recheck can tell whether every loop has a rank. Pairing locations, simplifying and coverage are the subject of this project. |
| Look again when | Python's standard library finds strongly connected components. |
| Clean recheck | Uses `graphlib` and the 25 lines, never NetworkX. |
| Tests | `test_loops.py` compares both with the definition of a loop, on self-loops, nested loops, parallel edges, sides that stand still and 400 random graphs. |

### Formulas

| | |
| --- | --- |
| Considered | The official Python binding, bitwuzla 0.11.1. |
| Now | `terms.py` and `smtlib.py` build, read and print formulas. The pinned Bitwuzla program decides them. |
| Deleted | Nothing. One function that only the search uses left the trusted part, for `learn.py`. |
| Clean recheck | Loads both. This is the reason for the decision. |
| Tests | `test_terms.py`, `test_smtlib.py`, `test_binding.py`. |

[The trial](#the-trial-of-the-bitwuzla-library) below has the measurements.

### Configuration, reports and running things

| | |
| --- | --- |
| Now | `tomllib`, `json`, `dataclasses`, `argparse`, `subprocess` and `concurrent.futures` from the standard library, pytest for tests, ruff for style. |
| Called from | Everything. |
| Deleted | `parity/baseline.py` no longer has contracts of its own. All theorems are in `parity/contracts.toml`, and the inputs of both tools are written from it. |
| Still ours | What the records mean. `parity/candidate.py` runs the command line tool like anybody else would, and `os.wait4` measures it. |
| Tests | `test_parity*.py`. |

## The trial of the Bitwuzla library

Section 5.2 of the contract asks whether the library could take over from `terms.py` and
`smtlib.py`. `tools/binding` has both modules a second time, written on top of the library, and
`compare.py` builds finished proofs with them. The rules of the proof are the same code in both
cases. [binding.json](binding.json) has the results.

| | both bit-flip proofs | `s000`, with vectors |
| --- | ---: | ---: |
| Obligations | 178 | 80 |
| Same names, kinds and expected answers | all | all |
| Assertions that are the same term after simplification | 4,526 | 1,855 |
| Assertions that the library proves equivalent | 41 | 0 |
| Assertions that differ | 0 | 0 |
| Same answers from the pinned program | all | all |

So the library can do it, as fast as our modules and its files are a sixth shorter. It would not
spare us anything, though, for three reasons.

1. **The clean recheck needs these parts anyway.** It builds every obligation again and compares it with the saved one. For that it constructs terms, substitutes, reads and prints, with the standard library alone. If the search used the library for the same things, there would be two complete implementations, and one more way for them to differ.
2. **The library reads too much.** Of twelve texts that no saved proof may contain, its parser accepts seven, among them a quantifier, two questions in one file, no question at all, and solver options. Our reader refuses all twelve. Checking a file from somebody else is what it is for.
3. **Its text is not a stable identity.** The same proof printed in a new process comes out differently for two of the three proofs, because the order of terms depends on what the process built before. Our files are named by their hashes. It also drops the comments that say which rule an assertion comes from.

The four obligations per proof whose files declare fewer variables are harmless: its simplifier
removes variables that do not matter.

What stays is therefore `terms.py`, 899 lines, and `smtlib.py`, 375 lines. Evaluating a term with
concrete values is part of the first. It has a purpose of its own: a counterexample is replayed on
the semantics during a clean recheck, where no emulator is present.

**When to look again:** if the clean recheck may use a compiled package one day, or if the library
offers a strict reader and a printer whose output depends on the formula alone.

## Other general parts that we keep

| Part | Why no library does it | Look again when |
| --- | --- | --- |
| `modular.py`, 90 lines. All linear relations among samples modulo 2^64. | Elimination over the rationals or a field finds other relations: 2 has no inverse here, and "x is even" is a relation. Section 5.3 leaves this to us. `test_modular.py` has pivots without an inverse, narrow congruences and held-out samples. | A library offers Howell forms over `Z/2^k` without compiling a computer algebra system. |
| `floats.py`, 489 lines. Two thirds are arithmetic on the bits of a number, in four rounding modes. | A counterexample is evaluated during the clean recheck. Python's own floats only round to nearest, and lose the bits of a NaN, which x86 and Arm choose differently. angr's have the same limits (X43 to X45). | Python can do both. |
| `aliasing.py`, 433 lines. Asks first where addresses lie, and then what memory holds. | Bitwuzla runs out of time. Copying 32 bytes at once or 4 bytes eight times takes it five minutes as one question, and a hundredth of a second as two (X56). A question gets one minute. | Bitwuzla answers the question as it is in time. |
| `native.py`, 590 lines. Runs a function on the real processor, or in QEMU, from given registers and memory. | Unicorn 2.1.4 has no AVX, and does not notice some faults (X52 to X55). It spoils the upper half of a register in `pshufb`, and computes `phaddw` wrongly if both operands are the same register. An independent judge has to start from any state at any address, and we know of no package that does. | Unicorn is built from a newer QEMU, with AVX. |
| `tracing.py`, 372 lines. Runs a function one instruction at a time and lists its loads and stores. | Unicorn lists them too, but it is not the processor. Valgrind reads code with VEX, as our lifter does, so both would make the same mistake. DynamoRIO and Pin are programs that would have to be installed first. python-ptrace wraps the system call, which is 20 of these lines. | Such a program comes as a Python package. |
| `picture.py`, 235 lines. Draws an alignment graph as SVG. | Every bundle has the picture, and Graphviz is a program that would have to be installed first. NetworkX can place nodes, but not route the edges of nested loops around boxes of text. | Somebody wants pictures of graphs with dozens of nodes. |
| `instructions.py`, 619 lines. What Capstone says about an instruction, made exact. | Capstone recognizes an instruction, but does not say which flags are undefined after a shift by zero, or which memory operand has to be aligned. The Intel and Arm manuals do. Each of its tables corrects a row from X05 to X40, and `test_exceptions.py` fails if an entry changes nothing. | Capstone's metadata has these facts. The same test says so, row by row. |
| `parity/checker`. Runs the authors' tool under enforced limits. | Docker, `prlimit` and `taskset` do the enforcing. What is ours is the record of it. | |
| `parity/listing.py`. The notation of a tool from 2019. | Nobody else reads it. | |
