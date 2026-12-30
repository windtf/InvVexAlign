# What a contract can say

The table in the [README](../README.md#write-your-own-case) has the settings that most cases need. This page has the others. All of them need `schema = 2`, and most came with the comparison with the PLDI 2019 checker, which can state claims that no C function would make.

## Where inputs and results are

A function takes each input from the place that its side of the case names, and leaves each result in such a place. That can be any register, a part of one, or a condition flag:

```toml
[left]
arguments = { X = "ah", CARRY = "cf", V = "ymm3" }
results = { SUM = "eax", ZERO = "zf" }
clobbers = ["rbx"]

[contract]
inputs = { X = 8, CARRY = 1, V = 256 }
results = { SUM = 32, ZERO = 1 }
```

| Setting | Meaning |
| --- | --- |
| `contract.inputs` | widths of 1, 8, 16, 32, 64, 128 or 256 bits. Whatever is above an input in its register can be anything |
| `contract.results`, `left.results`, `right.results` | the results by name, how wide they are, and where each function leaves them. `contract.returns = 32` is short for one result in the usual register |
| `left.clobbers`, `right.clobbers` | registers that this function need not preserve, although its calling convention says so |

A caller expects some registers back as they were, such as `rbx`. A result in one of them takes only its own bits. With a result of 8 bits in `bl`, the function still has to preserve bits 8 to 63 of `rbx`, and the proof shows it. A result that fills the whole register leaves nothing to preserve, so the case has to name that register in `clobbers`. It can also do so for a smaller result, if the function may change the rest. Each such exception stands among the assumptions in `result.json`.

## Conditions

`contract.assume` holds SMT-LIB terms, each with a name. A term can use the inputs, and `memory`, which is what both functions find there at the start:

```toml
[contract.assume]
"N is small" = "(bvule N #x000000000000000f)"
"P points to a zero" = "(= (select memory P) #x00)"
```

Under the historical profile, a term can also use what only one of the functions starts with, such as `L.rbx` or `R.stack`.

## The historical profile

`contract.profile = "strict"` is the usual one. The claim is about calls that keep to the calling convention, and it includes that both functions stay inside their memory.

`"historical"` is the contract of the 2019 checker. It takes nothing for granted but the conditions on the inputs. All of memory is compared, and each function has a stack of its own. What a function does to memory that no region describes is no error. Whether it stays inside the regions is a separate claim.

Only a historical contract can also say these things. Each changes the claim, so each stands among the assumptions in `result.json`:

| Setting | Meaning |
| --- | --- |
| `contract.memory = "ignored"` | nobody looks at memory afterwards |
| `contract.frames = "shared"` | the stack is memory like any other, and both functions start with the same |
| `contract.ends = "before the return"` | the claim ends just before the return instruction. A function may lose its return address, and its stack pointer can be an input or a result |
| `contract.stack_above = 4096` | with `ends`, how many bytes from the stack pointer on belong to the function, too |
| `contract.rounds = 2` | no run enters a block more often than that |
| `contract.indices = [16, 0xfffffff0]` | the index register of every access to memory lies in this range |
| `contract.nans = "at most one"` | no sum or product of floating-point numbers has two operands that are NaNs. Then the order of the operands does not matter |

## Faults

A division by zero stops a function, and so does a quotient that does not fit, or a misaligned address in an instruction that needs an aligned one. The strict claim is that nothing of this happens. Under the historical profile, a fault is one more way to end, and a proof shows that both functions end with the same one.

An input on which a fault stops only one of them, or each with a signal of its own, rules out that proof. But it is not a difference. For a difference, both functions have to return, and the caller has to find two different results. Here one of the results does not exist. So the verdict is `UNKNOWN`, and the reason names the input. `fault.json` keeps it, with both signals, the places in the code, and every load and store up to there, and `aligncheck replay FOLDER/fault.json` runs it again. The search goes on after such an input. If there is another one on which both functions return and leave different results, the verdict is `DIFFERENT`, and the finding stands next to it.

## Help for the search

The search for an alignment is automatic. If it fails, a case can name the equation that should hold wherever the two programs meet:

```toml
[search]
predicate = "(= L.rdi (bvadd P (bvshl R.rax #x0000000000000002)))"
predicate_with_memory = true
```

`predicate_with_memory` adds that both memories are equal there. A wrong equation cannot make a wrong proof, only none. The evidence says that there was help, so nobody can take the result for an automatic one.

## Tests that never end

A loop over a string ends where memory has a zero, and in random memory the next one can be a billion words away. If too few of the planned tests end, the solver looks for inputs of short runs. The planned tests in which neither function came to an end are listed in `result.json`, under `tests without an end`. They say nothing about the two functions. A test in which only one of them ends does, and it stands in the way of a proof.
