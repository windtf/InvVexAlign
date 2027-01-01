# What a contract can say

The table in the [README](../README.md#write-your-own-case) has the settings that most cases need. This page has the others. All of them need `schema = 2`, and most came with the comparison with the PLDI 2019 checker, which can state claims that no C function would make.

## Programs in other files

A case file names an ELF file and a function in it. If all you have is assembly text, an object file or raw machine code, an assembler and a linker make an ELF file of it:

```sh
clang --target=x86_64-linux-gnu -c -o code.o code.s        # assembly text
ld.lld -shared -o code.so code.o                           # an object file

printf '.globl f\n.type f, %%function\nf: .incbin "code.bin"\n.size f, . - f\n' > code.s        # raw machine code
```

The digest in the case file then pins the exact bytes that a proof is about.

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

Under the historical profile, a term can also use what only one of the functions starts with, such as `L.rbx`, `R.ecx`, `L.cf` or `R.stack`.

`contract.must_admit` has terms of the same kind, for inputs that the conditions must not rule out.

## Memory without a length

A function that looks for the zero at the end of a string is not told how long the string is. The contract still has to say which bytes may be read, or no proof could show that every load is allowed. `contract.unseen` names the inputs that only the contract speaks about, and that neither function gets:

```toml
[contract]
inputs = { S = 64, Room = 64 }
unseen = ["Room"]
regions = [{ name = "string", base = "S", count = "Room", stride = 1, access = "read-only" }]

[contract.assume]
"there is some memory" = "(distinct Room #x0000000000000000)"
"its last byte is zero" = "(= (select memory (bvsub (bvadd S Room) #x0000000000000001)) #x00)"
```

A proof is about every value of `Room` that the conditions allow, and here that means every string. [`benchmarks/strict/strlen-strict.toml`](../benchmarks/strict/strlen-strict.toml) does the same for a function that reads whole words. There, the memory has to end where a word ends.

A proof about a loop then has to know that there is still a zero ahead. So the search takes what the contract says about a whole region, and tries whether it also holds for the part from some pointer on. This is a guess like all others. It only counts if the solver confirms it on every edge.

## Conditions at the end

Two results can be related without being equal. `contract.ensure` says how. Its terms can use the inputs, and whatever the two functions leave behind: a register or a part of one, a flag, `L.public` for the memory that the caller sees, and `L.stack` for the stack of the left function.

```toml
[contract.ensure]
"the left one counts in fours" = "(= L.rax (bvshl R.rax #x0000000000000002))"
"both agree about zero" = "(= (concat #b0000000 L.zf) R.cl)"
```

`EQUIVALENT` then says that all results are equal and that these conditions hold. `DIFFERENT` comes with an input for which one of them does not.

A contract may compare nothing else. But then the functions must be able to leave something behind that breaks a condition. One that holds whatever they do, such as `L.eax` being below 16 or not, asks for nothing, and so there is no proof.

Together with `contract.assume`, this states one step of a proof by hand. Take the bodies of two loops as the two functions. If the condition holds before one pass through each, does it hold afterwards?

```toml
[contract]
inputs = {}
profile = "historical"

[contract.assume]
"the pointer follows the index" = "(= R.rdi (bvadd L.rdi (bvshl L.rcx #x0000000000000002)))"

[contract.ensure]
"the pointer follows the index" = "(= R.rdi (bvadd L.rdi (bvshl L.rcx #x0000000000000002)))"
```

A condition about one way through the code starts with what tells this way from the others, as in `(=> (= L.edx #x00000001) (= L.rcx #x0000000000000000))`.

## The historical profile

`contract.profile = "strict"` is the usual one. The claim is about calls that keep to the calling convention, and it includes that both functions stay inside their memory.

`"historical"` is the contract of the 2019 checker. It takes nothing for granted but the conditions on the inputs. All of memory is compared, and each function has a stack of its own. What a function does to memory that no region describes is no error. Whether it stays inside the regions is a separate claim.

Every proof takes the code of the two functions, and the constants that they read, for what the file says. A strict contract keeps all stores away from there, and the proof shows it. A historical contract does not, so the tool asks about it. For each store to public memory, the solver has to show that it changes neither the code nor a constant of its own function. Without that answer there is no `EQUIVALENT`. A recheck asks the same, also for a proof from a version that did not ask. The lifter refuses such a store before that if it knows the address. If a function writes there in a test run, the verdict is `UNKNOWN` at once. [`tests/integration/test_itself.py`](../tests/integration/test_itself.py) shows five ways to such a store, and one that only a single input out of 2^32 takes.

One assumption remains: no caller hands over the code itself as memory to write to. So a store may go to a writable region with a base that is an input, or to a stack that both functions share, wherever that is. This excuses only the store itself. It leaves out no input, and every other store has to spare the code for all inputs of the claim. The tool cannot excuse a store to memory that no region names. So if a function stores through a pointer from its caller, name that memory as a region, or add a condition that keeps the pointer away from the code:

```toml
[contract.assume]
"P is above the code" = "(bvuge P #x0000000100000000)"
```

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
