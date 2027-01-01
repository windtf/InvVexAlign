# Benchmarks

InvVexAlign proved all 59 comparisons from [PLDI 2019](https://theory.stanford.edu/~aiken/publications/papers/pldi19.pdf) automatically under the conditions in the case files. The full suite has 91 cases.

| Directory | Cases | What they compare |
| --- | ---: | --- |
| [pldi19](pldi19) | 64 | The 59 paper cases and 5 variants that check a returned sum or change a calculation |
| [wider](wider) | 20 | x86-64 loops and AArch64 loops that use NEON vector instructions |
| [strict](strict) | 5 | Two string length functions and variants with limits on which bytes they may read |
| [beyond](beyond) | 2 | Two comparisons that use `lzcntq`, an instruction that counts leading zero bits and that STOKE does not support |

From the repository root, run `make setup`. Then run four cases, all cases, or one case with a second check of its saved evidence.

```bash
.venv/bin/python benchmarks/run.py --smoke
.venv/bin/python benchmarks/run.py
.venv/bin/python benchmarks/run.py pldi19/strlen --recheck
```

The runner uses `--native` by default. This runs the binaries on the host processor and requires x86-64 Linux. On other hosts, use `--no-native` to replay differences with the Unicorn emulator. [Unicorn can give a wrong sum](../docs/exceptions.md#unicorn) when both inputs to `phaddd` use the same register. Without native replay, that can leave a case at `UNKNOWN`. Neither supplied wrong-sum variant uses that instruction. Both should give `DIFFERENT`.

Use `--jobs` to run multiple cases at once and `--solver-jobs` to set the number of solver processes per case. The runner saves evidence in `runs/benchmarks/<case name>/` and writes the summary to `runs/benchmarks/results.json`. [Expected results](expected.toml) include the reason for each `UNKNOWN`. The two strict `strlen` cases with this verdict must report a read outside the public region. A timeout fails the check.
