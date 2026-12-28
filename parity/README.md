# The comparisons of the PLDI 2019 paper

The paper [*Semantic Program Alignment for Equivalence Checking*](https://theory.stanford.edu/~aiken/publications/papers/pldi19.pdf) reports 59 comparisons: 28 loops from the TSVC suite, each compiled by GCC 4.9.2 with `-O1` and compared with two optimized versions, plus three examples. This folder holds all 59, as machine code, with everything needed to make them again. The [results](../docs/parity.md) are on their own page.

| Here | What it is | Made by |
| --- | --- | --- |
| `benchmarks.json`, `paper.json` | the list of comparisons, and the outcomes in the paper's Figure 10 | hand |
| `toolchain.json` | the compilers, pinned by hash | hand |
| `sources/` | the authors' C files, linker scripts, options and read-only data, unchanged | `importer.py` |
| `archive/` | the assembly text of both functions in each of the authors' 56 archived runs, and how the run ended | `importer.py` |
| `tests/` | the test inputs that came with the three examples | `importer.py` |
| `binaries/` | seven binaries, and their disassembly | `rebuild.py` |
| `manifest.json` | one record per comparison: both functions, their hashes and origin, the reference's contract, the paper's outcome | `manifest.py` |
| `baseline/checker.json` | what the authors' checker says when it runs here | `checker.py` |
| `baseline/invexalign.json` | what this project's tool said before it learned any of this | `baseline.py` |
| `baseline/suite.json`, `baseline/suite.md` | the outcomes of the project's own 40 cases at that time, and the report on them | `suite.py` |

Each script says at its top how to run it. `make parity-prepare` rebuilds the binaries, compares them with the committed ones and validates the manifest. It needs Docker. `python3 parity/importer.py ARTIFACT --check` repeats the import from a checkout of the [authors' repository](https://github.com/bchurchill/pldi19-equivalence-checker/tree/2e7707be99c10828970f1d96c2bcbb058936cbdc).

## Are these the programs from the paper?

The authors published their sources and the logs of their runs, but no binaries. The logs contain both functions as assembly text, so a rebuilt function can be compared with the one that the authors verified. `manifest.py` does this for all 112 TSVC functions: names, operands, constants, branch targets and padding.

All 112 agree. Only the address of the code differs, by a fixed distance, which these functions cannot observe.

That took the right compiler. "GCC 4.9.2" is not enough to say which one it was:

| Compiler for `-O1` and `-O3` | Functions that agree with the archive |
| --- | ---: |
| Debian 8's GCC 4.9.2 | 112 of 112 |
| the official `gcc:4.9.2` image | 110 of 112 |
| GCC 4.9.4, which the authors' Docker image has today | 76 of 112 |

Clang's side was built by Clang 3.4 from the authors' image in every case.

For the three examples there is no archived run to compare with. They come from the same compiler and the flags in the authors' makefiles. APLAS17 is linked in the authors' image, because its run script names the address of a variable, and there the variable lies at that address.

## Three oddities

- `s127-llvm` counts as vectorized in Figure 10, but the archived listing has no vector instruction, and neither has our build.
- `vdotr` returns a sum, yet the authors' runs never compared it. The logs say so: their final condition lists `%rbx %rsp %rbp %r12 %r13 %r14 %r15` and memory, without `%rax`. `sum1d` has `%rax` on its list. The manifest records what the authors checked, and here the sum counts for both.
- The authors' run script passes `--rodata` to a kernel on its list whatever the compiler.

The sources and the archive are the work of the artifact's authors, under the [Apache License 2.0](sources/LICENSE) and the [copyright notices](sources/COPYRIGHT) that came with them. `strlen` is adapted from the GNU C Library.
