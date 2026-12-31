from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache, partial
from pathlib import Path

import capstone

from invexalign import image, instructions
from invexalign.case import from_mapping

HERE = Path(__file__).resolve().parent
OUT = HERE / "inventory"
PINS = HERE / "frozen.json"
REVISION = "2e7707be99c10828970f1d96c2bcbb058936cbdc"
OPCODES = 3873
HANDLED = 2471
ENUM_SHA256 = "c259611da605a1ac38d0730438a0fc872d5ae130b9d7b3e04577f217dce4818d"
NATIVE_LOADS = {"CVTDQ2PD_XMM_M64", "CVTPS2PD_XMM_M64"}
FILES = ("catalog.json", "probes.json", "probes.so", "reference.json")
CONTROLS = {"ctrl_equal": "yes", "ctrl_different": "no", "ctrl_unsupported": "unsupported"}
TABLES = "opcode.enum opcode.att opcode.intel arity type properties must_read must_write must_undef flag rex mem_index".split()
WIDTHS = {"AL": 8, "RH": 8, "CL": 8, "AX": 16, "DX": 16, "EAX": 32, "RAX": 64, "MM": 64, "XMM": 128, "XMM_0": 128, "YMM": 256, "ST": 80, "ST_0": 80}
IMMEDIATE = {"ONE": "const-1", "ZERO": "const-0", "THREE": "const-3", **{f"IMM_{n}": f"imm{n}" for n in (8, 16, 32, 64)}}
SETCC = {"CF": "b", "OF": "o", "SF": "s", "ZF": "e", "PF": "p"}
FLIP = "xorq $0x1, %rax"
X86 = "x86_64"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n")


def decoder():
    cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    cs.detail = True
    return cs


def width(types, op):
    for kind in types:
        if kind in WIDTHS:
            return WIDTHS[kind]
        if match := re.match(r"(?:R|M|MOFFS|IMM|REL)_(\d+)", kind):
            return int(match[1]) * (8 if kind.endswith("_BYTE") else 1)
    return {"cbw": 16, "cwd": 16, "cdq": 32, "cwde": 32, "cqo": 64, "cdqe": 64, "clc": 1, "cmc": 1, "stc": 1}.get(op, 0)


def immediate(types):
    return next((IMMEDIATE[t] for t in types if t in IMMEDIATE), "none")


def addressing(op, types, n):
    if op in ("pop", "push", "pushq", "pushw", "leave", "enter", "ret", "call", "pushfq", "popfq"):
        return "stack"
    if any(t.startswith("MOFFS") for t in types):
        return "moffs"
    if any(t.startswith("M_") for t in types):
        if n % 3 == 1 and not types[0].startswith("M_"):
            return "disp"
        return "sib" if n % 3 == 2 else "reg-indirect"
    return "none"


def fields(n, row):
    types = re.findall(r"Type::(\w+)", row["type"])
    require(len(types) == int(row["arity"]), f"wrong operand count at opcode {n}")
    op = json.loads(row["opcode.intel"])
    properties = [re.findall(r"Property::(\w+)", p) for p in row["properties"].split(",")][: len(types)]
    return dict(
        number=n,
        opcode=row["opcode.enum"],
        operation=op,
        att=json.loads(row["opcode.att"]),
        width=width(types, op),
        operands=types,
        properties=properties,
        addressing=addressing(op, types, n),
        immediate=immediate(types),
        flags={name: re.findall(r"eflags_(\w+)\(", row[f"must_{key}"]) for name, key in (("reads", "read"), ("writes", "write"), ("undef", "undef"))},
        mode="64-bit",
        features=re.findall(r"Flag::(\w+)", row["flag"]),
        rex=bool(int(row["rex"])),
        mem_index=int(row["mem_index"]),
    )


def exclusion(entry):
    op = entry["operation"]
    if entry["addressing"] == "stack":
        return "changes the stack frame"
    if op in ("div", "idiv"):
        return "integer division can fault on zero or quotient overflow"
    if op.startswith(("rcp", "rsqrt", "vrcp", "vrsqrt")):
        return "processor-dependent reciprocal estimate"
    if op == "xchg" and entry["mem_index"] >= 0:
        return "implicit locked memory exchange"
    if op in ("vzeroall", "vzeroupper"):
        return "changes all vector registers beyond the 32-byte result"
    return ""


def indexed(lines):
    rows = {}
    for line in lines:
        n, *values = line.split("\t")
        require(int(n) not in rows, f"duplicate handler result {n}")
        rows[int(n)] = values
    return rows


def extract(stoke_dir, supported_tsv=None, out=OUT):
    root = stoke_dir / "src/ext/x64asm/src"
    files = {k: root / (k if "." in k else k + ".table") for k in TABLES}
    tables = {k: [line.partition("//")[0].removeprefix(",").strip() for line in path.read_text().splitlines()] for k, path in files.items()}
    require(all(len(t) == OPCODES for t in tables.values()), "incomplete opcode tables")
    entries = [fields(i, dict(zip(TABLES, values, strict=True))) for i, values in enumerate(zip(*tables.values(), strict=True), 1)]
    inputs = {p.name: sha(p) for p in [*files.values(), root / "x86.csv", *sorted((stoke_dir / "src/validator/handlers").glob("*_handler.cc"))]}
    require(inputs["opcode.enum"] == ENUM_SHA256, "opcode.enum does not match the pinned x64asm revision")
    if supported_tsv is None and (stoke_dir.parent / "supported.tsv").exists():
        supported_tsv = stoke_dir.parent / "supported.tsv"
    if supported_tsv is not None:
        support = indexed(supported_tsv.read_text().splitlines())
        inputs["supported.tsv"] = sha(supported_tsv)
    else:
        support = None
    encoded = supported_tsv.with_name("encoded.tsv") if supported_tsv else None
    if encoded and encoded.exists():
        codes = indexed(encoded.read_text().splitlines())
        inputs["encoded.tsv"] = sha(encoded)
    else:
        codes = query_handlers(stoke_dir, entries)
    if support is None:
        support = {n: [entries[n - 1]["att"], a, "ComboHandler"] for n, (a, _) in codes.items()}
    require(len(support) == HANDLED and codes.keys() == support.keys() and set(codes) <= set(range(1, OPCODES + 1)), "incomplete ComboHandler query")
    canonical = {}
    for entry in sorted(entries, key=lambda e: e["operation"] == "sal"):
        n = entry["number"]
        entry["status"] = "excluded"
        if n not in support:
            entry["excluded_reason"] = "not supported by the authors' ComboHandler"
            continue
        att, _, handler = support[n]
        asm, code = codes[n]
        require(att == entry["att"] == asm.split()[0], f"wrong handler opcode {n}")
        entry.update(handler=handler, asm=asm, encoding=code)
        if why := exclusion(entry):
            entry["excluded_reason"] = why
        elif code in canonical:
            entry["excluded_reason"] = f"duplicate encoding of {canonical[code]}"
        else:
            canonical[code] = f"x86_64:{entry['opcode']}"
            entry.update(status="included", id=canonical[code])
    catalog = dict(stoke_revision=REVISION, inputs=inputs, controls=CONTROLS, entries=entries)
    validate_catalog(catalog)
    save(out / "catalog.json", catalog)
    print(f"{len(entries)} opcodes, {len(canonical)} included, {len(entries) - len(canonical)} excluded")
    return catalog


def validate_catalog(catalog):
    entries = catalog["entries"]
    require(catalog["stoke_revision"] == REVISION and catalog["controls"] == CONTROLS, "wrong revision or controls")
    require([e["number"] for e in entries] == list(range(1, OPCODES + 1)) and len({e["opcode"] for e in entries}) == OPCODES, "missing or duplicate opcode")
    require(sum("handler" in e for e in entries) == HANDLED, "missing handler result")
    require(
        catalog["inputs"].get("opcode.enum") == ENUM_SHA256 and all(re.fullmatch("[0-9a-f]{64}", v) for v in catalog["inputs"].values()),
        "invalid source digest",
    )
    included = {}
    for e in entries:
        name = e["opcode"]
        types = e["operands"]
        require(
            e["operation"]
            and e["width"] == width(types, e["operation"])
            and e["immediate"] == immediate(types)
            and e["mode"] == "64-bit"
            and e["addressing"] == addressing(e["operation"], types, e["number"])
            and set(e["flags"]) == {"reads", "writes", "undef"}
            and len(types) == len(e["properties"]),
            f"incomplete form {name}",
        )
        if e["status"] == "included":
            require(e.get("id") == f"x86_64:{name}" and "encoding" in e and not exclusion(e), f"invalid form ID or unsafe form {name}")
            included[e["id"]] = e
        else:
            require(e["status"] == "excluded" and e.get("excluded_reason", "").strip(), f"missing exclusion reason for {name}")
    canonical = {e["encoding"]: key for key, e in included.items()}
    require(len(canonical) == len(included), "duplicate encoding in the probes")
    for e in entries:
        if e["status"] == "excluded" and "handler" in e:
            reason = exclusion(e)
            if not reason:
                require(e["encoding"] in canonical, "excluded form has no canonical encoding")
                reason = "duplicate encoding of " + canonical[e["encoding"]]
            require(e["excluded_reason"] == reason, "incorrect exclusion reason")
    require(included, "no included forms")
    return included


def address(entry, cs):
    code = bytes.fromhex(entry["encoding"])
    text = entry["asm"]
    if entry["addressing"] in ("disp", "sib"):
        (insn,) = cs.disasm(code, 0)
        i = insn.modrm_offset
        require(i and code[i] & 0xC7 == 7 and "(%rdi)" in text, f"unexpected address in {text}")
        if entry["addressing"] == "disp":
            replacement, operand = bytes([code[i] | 64, 32]), "0x20(%rdi)"
        else:
            replacement, operand = bytes([code[i] - 3, 0x77]), "(%rdi,%rsi,2)"
        code = code[:i] + replacement + code[i + 1 :]
        text = text.replace("(%rdi)", operand)
    (insn,) = cs.disasm(code, 0)
    require(insn.size == len(code) and not instructions.refusal(X86, insn), f"cannot decode {text}")
    return text, insn


def stoke(symbol, lines):
    body = "\n  ".join(lines)
    return f"  .text\n  .globl {symbol}\n  .type {symbol}, @function\n.{symbol}:\n  {body}\n  retq\n.size {symbol}, .-{symbol}\n"


def comparison(symbol, lines, different=False, inputs="{ %rdi %rsi %rdx %rcx }"):
    return dict(
        stoke_target=stoke(symbol, lines),
        stoke_rewrite=stoke(symbol, [*lines, FLIP] if different else lines),
        def_in=inputs,
        live_out="{ %rax }",
        heap_out=any("(%rdi" in line for line in lines),
    )


def probe(entry, cs):
    text, insn = address(entry, cs)
    op = insn.mnemonic
    before = ["movq %rsi, %rax"]
    after = []
    if entry["addressing"] == "sib":
        before.append("xorl %esi, %esi")
    if op in ("bsf", "bsr"):
        source = text.partition(" ")[2].rsplit(", ", 1)[0]
        before.append(f"orb $0x1, {source}" if "(%rdi" in source else "orq $0x1, %rcx")
    if op in ("bt", "btc", "btr", "bts") and "(%rdi" in text and "IMM_8" not in entry["operands"]:
        before.append("andl $0xf, %ecx")
    if "CL" in entry["operands"]:
        before.append("andl $0x7, %ecx")
    for reg in sorted(set(re.findall(r"%[xy]mm\d+", text))):
        move = "vmovdqu" if reg.startswith("%y") else "movdqu"
        before.append(f"{move} {64 + 32 * int(reg[4:]):#x}(%rdi), {reg}")
    flags = instructions.flag_use(X86, insn)
    if flags.tests or "CL" in entry["operands"]:
        before.append("cmpq %rcx, %rdx")
    for index, (flag, condition) in enumerate(SETCC.items()):
        if flag in flags.sets:
            after.append(f"set{condition} {16 + index:#x}(%rdi)")
    if text.endswith(("%xmm0", "%ymm0")):
        after.append("vmovdqu %ymm0, (%rdi)" if text.endswith("%ymm0") else "movdqu %xmm0, (%rdi)")
    elif op in ("xadd", "xchg", "cmpxchg", "mul", "imul", "cwd", "cdq", "cqo"):
        after.append("movq %rdx, 0x8(%rdi)")
        if op in ("xadd", "xchg"):
            after.append("movq %rcx, 0x18(%rdi)")
    elif text.endswith(("%dl", "%dh", "%dx", "%edx", "%rdx")):
        after.append("movq %rdx, %rax")
    symbol = f"probe_{entry['number']}"
    target = bytes(insn.bytes).hex()
    _, separator, suffix = entry["opcode"].partition("_")
    opcode = entry["att"] + separator + suffix.lower()
    text += f" # OPC={opcode}"
    engines = ["native"] if entry["opcode"] in NATIVE_LOADS or op.startswith("v") else ["unicorn", "native"]
    return dict(
        symbol=symbol,
        before=before,
        after=after,
        target=target,
        engines=engines,
        form=f"{op} {instructions.form(X86, insn)}",
        **comparison(symbol, [*before, text, *after]),
    )


def probes_for(catalog):
    cs = decoder()
    probes = {key: probe(entry, cs) for key, entry in validate_catalog(catalog).items()}
    for key in CONTROLS:
        unsupported = key == "ctrl_unsupported"
        text = "lzcntq %rsi, %rax" if unsupported else "movq %rsi, %rax"
        probes[key] = dict(
            symbol=key, before=[], after=[], target="f3480fbdc6" if unsupported else "4889f0", **comparison(key, [text], key == "ctrl_different")
        )
    return probes


def assembly(probes):
    lines = [".text"]
    for row in probes.values():
        target = ".byte " + ", ".join(f"0x{v:02x}" for v in bytes.fromhex(row["target"]))
        for suffix in ("", "_wrong"):
            name = row["symbol"] + suffix
            lines.extend([f".globl {name}", f".type {name}, @function", f"{name}:", *row["before"], target, *row["after"]])
            if suffix:
                lines.append(FLIP)
            lines.extend(["retq", f".size {name}, .-{name}"])
    return "\n".join(lines) + "\n"


def build_probes(out=OUT, cc="clang-18", ld="ld.lld-18", only_gen=False):
    probes = probes_for(read(out / "catalog.json"))
    source = out / "probes.s"
    source.write_text(assembly(probes))
    if not only_gen:
        subprocess.run(
            [
                cc,
                "--target=x86_64-linux-gnu",
                "-nostdlib",
                "-shared",
                "-fuse-ld=lld",
                f"--ld-path={shutil.which(ld) or ld}",
                "-Wl,--build-id=none",
                str(source),
                "-o",
                str(out / "probes.so"),
            ],
            check=True,
        )
        validate_library(out / "probes.so", probes)
    save(out / "probes.json", dict(catalog_sha256=sha(out / "catalog.json"), probes=probes))
    print(f"{len(probes)} pairs including {len(CONTROLS)} controls")


def validate_library(path, probes):
    binary = image.load(path.read_bytes())
    symbols = {s.name: s for s in binary.symbols if s.kind == "function"}
    cs = decoder()
    att = decoder()
    att.syntax = capstone.CS_OPT_SYNTAX_ATT

    def normalized(line):
        return re.sub("0x[0-9a-f]+", lambda m: str(int(m[0], 16)), line.replace(" ", ""))

    for row in probes.values():
        name = row["symbol"]
        require(name in symbols and name + "_wrong" in symbols, f"missing probe pair {name}")
        code = binary.code(symbols[name])
        wrong = binary.code(symbols[name + "_wrong"])
        decoded = list(cs.disasm(code, 0))
        harness = [*row["before"], None, *row["after"], "retq"]
        require(
            len(harness) == len(decoded)
            and sum(i.size for i in decoded) == len(code)
            and decoded[len(row["before"])].bytes.hex() == row["target"]
            and code.endswith(b"\xc3")
            and wrong == code[:-1] + bytes.fromhex("4883f001c3"),
            f"wrong probe pair {name}",
        )
        for expected, (_, _, mnemonic, operands) in zip(harness, att.disasm_lite(code, 0), strict=True):
            require(not expected or normalized(expected) == normalized(mnemonic + operands), f"changed probe body {name}")
        for i in [*decoded, *cs.disasm(wrong[-5:-1], 0)]:
            require(not instructions.refusal(X86, i), f"refused {name}: {i.mnemonic} {i.op_str}")


def probe_case(out, digest, symbol, wrong=False):
    args = dict(Buf="rdi", A="rsi", B="rdx", C="rcx")
    side = dict(binary="probes.so", sha256=digest, isa=X86, abi="sysv", arguments=args, symbol=symbol)
    region = dict(name="scratch", base="Buf", count=256, stride=1, align=32, access="read-write")
    contract = dict(inputs=dict.fromkeys(args, 64), returns=64, regions=[region])
    return from_mapping(
        dict(
            schema=2,
            name=symbol,
            left=side,
            right=side | {"symbol": symbol + "_wrong"} if wrong else side,
            contract=contract,
            tests=dict(residues=[0], patterns=["random", "zeros"]),
        ),
        out,
    )


def classify(code, diagnostic):
    if code is None:
        return "timeout"
    if code >= 0 and re.search(r"Instruction [^\n]+ is unsupported\.", diagnostic):
        return "unsupported"
    answers = re.findall(r"^Equivalent: (yes|no)\s*$", diagnostic, re.M)
    return answers[0] if code == 0 and len(answers) == 1 else "error"


def reference_run(binary, probe, timeout=10):
    with tempfile.TemporaryDirectory() as folder:
        command = [str(binary.resolve()), "--strategy", "bounded", "--bound", "2"]
        for role in ("target", "rewrite"):
            file = Path(folder) / f"{role}.s"
            file.write_text(probe["stoke_" + role])
            command.extend(["--" + role, str(file)])
        command.extend(["--def_in", probe["def_in"], "--live_out", probe["live_out"]])
        if probe["heap_out"]:
            command.append("--heap_out")
        try:
            done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
            code, raw = done.returncode, done.stdout
        except subprocess.TimeoutExpired as problem:
            code, raw = None, problem.stdout or b""
    text = raw.decode(errors="replace").strip()
    diagnostic = "\n".join(line for line in text.splitlines() if "is unsupported" in line or "Equivalent:" in line) or text[-600:]
    answer = classify(code, diagnostic)
    negative = "different" if probe["stoke_target"] != probe["stoke_rewrite"] else "error"
    return dict(status={"yes": "supported", "no": negative}.get(answer, answer), exit_code=code, diagnostic=diagnostic)


def validate_answer(row, expected=None):
    answer = classify(row["exit_code"], row["diagnostic"])
    status = {"yes": "supported", "no": "different" if expected == "no" else "error"}.get(answer, answer)
    require(row["status"] == status, "reference status contradicts the diagnostic for the probe or control")
    if expected:
        require(answer == expected, f"control expected {expected}, got {row}")
        if expected == "unsupported":
            require(re.search(r"Instruction lzcntq\s+[^\n]+ is unsupported\.", row["diagnostic"]), "the refusal does not name lzcntq")


def verify_controls(controls):
    require(controls.keys() == CONTROLS.keys(), "missing working control")
    for key, expected in CONTROLS.items():
        validate_answer(controls[key], expected)


def probe_reference(stoke_bin, out=OUT, jobs=1, timeout=10):
    probes = read(out / "probes.json")["probes"]
    ask = partial(reference_run, stoke_bin, timeout=timeout)
    controls = {key: ask(probes.pop(key)) for key in CONTROLS}
    verify_controls(controls)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = dict(zip(probes, pool.map(ask, probes.values()), strict=True))
    save(out / "reference.json", dict(stoke_bin_sha256=sha(stoke_bin), probes_sha256=sha(out / "probes.json"), controls=controls, results=results))
    print(Counter(r["status"] for r in results.values()))


def verified_inputs(out):
    probes = read(out / "probes.json")
    reference = read(out / "reference.json")
    verify_controls(reference["controls"])
    require(re.fullmatch("[0-9a-f]{64}", reference["stoke_bin_sha256"]), "missing checker digest")
    require(
        reference["probes_sha256"] == sha(out / "probes.json") and probes["catalog_sha256"] == sha(out / "catalog.json"),
        "probes do not match the catalog or reference",
    )
    expected = probes_for(read(out / "catalog.json"))
    require(expected == probes["probes"], "missing or changed probe")
    validate_library(out / "probes.so", expected)
    forms = {key: row for key, row in expected.items() if key not in CONTROLS}
    require(forms.keys() == reference["results"].keys(), "missing reference result")
    for result in reference["results"].values():
        validate_answer(result)
    require(any(r["status"] == "supported" for r in reference["results"].values()), "no working reference probe")
    return forms, reference["results"]


def digests(out):
    return {name: sha(out / name) for name in FILES}


def freeze(out=OUT, update_frozen_json=False):
    verified_inputs(out)
    save(out / "frozen.json", digests(out))
    if update_frozen_json:
        pins = read(PINS)
        pins["inventory"] = {"inventory/frozen.json": sha(out / "frozen.json"), "beyond/reference.json": sha(HERE / "beyond/reference.json")}
        save(PINS, pins)


def frozen_inputs(out):
    frozen = out / "frozen.json"
    require(frozen.exists() and read(frozen) == digests(out), "inventory is not frozen or has changed")
    if "inventory" in (pins := read(PINS)):
        require(pins["inventory"].get("inventory/frozen.json") == sha(frozen), "wrong inventory pin")
        require(pins["inventory"].get("beyond/reference.json") == sha(HERE / "beyond/reference.json"), "wrong beyond reference pin")
    return verified_inputs(out)


@contextmanager
def cached_binaries():
    from invexalign import run

    open_binary, load = run.open_binary, image.load
    projects = {}

    def cached(binary, abi, base):
        key = (binary, abi.isa, abi.name, base)
        if key not in projects:
            projects[key] = open_binary(binary, abi, base)
        return projects[key]

    run.open_binary = cached
    image.load = lru_cache(1)(load)
    try:
        yield
    finally:
        run.open_binary, image.load = open_binary, load


def measure(out, digest, symbol, solver, engines=("unicorn", "native")):
    from invexalign import bundle
    from invexalign.confirm import doubt
    from invexalign.recheck import recheck
    from invexalign.run import run

    case = probe_case(out, digest, symbol)
    proof = run(case, solver, jobs=1)
    accepted = False
    if proof.verdict == "EQUIVALENT":
        with tempfile.TemporaryDirectory() as folder:
            bundle.write(proof, case, Path(folder))
            checked = recheck(Path(folder), solver, case=case, jobs=1)
            accepted = checked.accepted
    wrong = run(probe_case(out, digest, symbol, True), solver, jobs=1, engines=engines)
    example = wrong.counterexample
    confirmed = example is not None and not doubt(wrong.problem, example.pair.sample, example.mismatch, example.replays)
    replayed = sorted({r.engine for r in example.replays if r.independent and r.result == "agrees"}) if example else []
    result = dict(
        verdict=proof.verdict,
        obligations=len(bundle.proof_of(proof).checked),
        rechecked=accepted,
        wrong_verdict=wrong.verdict,
        replay_confirmed=confirmed,
        replayed_on=replayed,
    )
    if not accepted or not confirmed:
        result.update(proof_reason=proof.reason, wrong_reason=wrong.reason)
    return result


def passed(result):
    return (
        result.get("verdict") == "EQUIVALENT"
        and result.get("obligations", 0) > 0
        and result.get("rechecked") is True
        and result.get("wrong_verdict") == "DIFFERENT"
        and result.get("replay_confirmed") is True
    )


def batch(out, digest, rows):
    from invexalign.solver import find_bitwuzla

    solver = find_bitwuzla()
    with cached_binaries():
        return {key: measure(out, digest, row["symbol"], solver, row["engines"]) for key, row in rows}


def report(reference, results):
    forms = {key: dict(authors_checker=reference[key], invexalign=row) for key, row in results.items()}
    gaps = [key for key, row in results.items() if reference[key]["status"] == "supported" and not passed(row)]
    return dict(forms=forms, authors_checker=Counter(reference[k]["status"] for k in results), invexalign=sum(map(passed, results.values())), parity_gaps=gaps)


def score(out=OUT, jobs=1, limit=None):
    probes, reference = frozen_inputs(out)
    frozen = sha(out / "frozen.json")
    rows = list(probes.items())[:limit]
    require(rows and jobs >= 1 and (limit is None or limit > 0), "no probes or workers selected")
    workers = min(len(rows), jobs)
    process = partial(batch, out, sha(out / "probes.so"))
    if workers == 1:
        results = process(rows)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            merged = {k: r for group in pool.map(process, [rows[i::workers] for i in range(workers)]) for k, r in group.items()}
        results = {k: merged[k] for k, _ in rows}
    require(frozen == sha(out / "frozen.json") and read(out / "frozen.json") == digests(out), "inventory changed during scoring")
    summary = report(reference, results)
    save(out / "invexalign.json", dict(frozen_sha256=frozen, results=results))
    save(out / "report.json", summary)
    print(f"{len(results)} scored, {len(summary['parity_gaps'])} parity gaps")


def check(out=OUT, live_sample=0):
    probes, reference = frozen_inputs(out)
    scores = read(out / "invexalign.json")
    require(scores["frozen_sha256"] == sha(out / "frozen.json"), "score uses another inventory")
    results = scores["results"]
    require(results.keys() == probes.keys(), "missing score")
    for key, row in results.items():
        required = {"verdict", "obligations", "rechecked", "wrong_verdict", "replay_confirmed", "replayed_on"}
        require(required <= row.keys(), f"missing proof or replay for {key}")
        engines = set(row["replayed_on"])
        require(engines <= set(probes[key]["engines"]) and bool(engines) == row["replay_confirmed"], f"invalid replay for {key}")
    expected = report(reference, results)
    require(read(out / "report.json") == expected, "separate results differ from the report")
    require(not expected["parity_gaps"], f"parity gaps: {expected['parity_gaps'][:10]}")
    if live_sample:
        rows = list(probes.items())
        sample = rows[:: max(1, len(rows) // live_sample)][:live_sample]
        live = batch(out, sha(out / "probes.so"), sample)
        require(all(map(passed, live.values())), "live sample failed")


def query_handlers(stoke_dir, entries):
    registers = {"RH": "dh ch", "R_8": "dl cl", "R_16": "dx cx", "R_32": "edx ecx", "R_64": "rdx rcx"}
    fixed = {"AL", "AX", "EAX", "RAX", "CL", "DX", "ONE", "ZERO", "THREE"}
    immediates = {8: 5, 16: 0x1234, 32: 0x12345678, 64: 0x123456789ABCDEF0}

    def operand(kind, index):
        if kind in registers:
            return f"Constants::{registers[kind].split()[int(index != 0)]}()"
        if kind in fixed:
            return f"Constants::{kind.lower()}()"
        if kind in ("XMM", "YMM", "XMM_0"):
            return f"Constants::{kind[:3].lower()}{index if kind != 'XMM_0' else 0}()"
        if re.fullmatch("M_(8|16|32|64|128|256)", kind):
            return f"M{kind[2:]}(Constants::rdi())"
        if kind.startswith("IMM_"):
            bits = int(kind[4:])
            return f"Imm{bits}({immediates[bits]:#x}ULL)"
        return ""

    source = r"""
#include "src/validator/handlers/combo_handler.h"
#include "src/ext/x64asm/include/x64asm.h"
#include <iostream>
#include <iomanip>
using namespace x64asm;
int main() {
  stoke::ComboHandler handler;
  Assembler assembler;
  auto emit = [&](int n, const Instruction& instr) {
    if (!handler.get_support(instr)) return;
    auto code = assembler.assemble(Code{instr});
    std::cout << std::dec << n << "\t" << instr << "\t";
    for (size_t i = 0; i < code.size(); ++i)
      std::cout << std::hex << std::setw(2) << std::setfill('0') << unsigned(code.data()[i]);
    std::cout << "\n";
  };
"""
    for entry in entries:
        args = [operand(t, i) for i, t in enumerate(entry["operands"])]
        if all(args):
            source += f"  emit({entry['number']}, Instruction({entry['opcode']}, {{{', '.join(args)}}}));\n"
    source += "}\n"
    root = stoke_dir.resolve()
    target = "bin/stoke_debug_verify"
    dry = subprocess.run(["make", "-nB", target], cwd=root, text=True, capture_output=True, check=True)
    links = [shlex.split(line) for line in dry.stdout.splitlines() if f"-o {target}" in line and "verify" in line]
    require(links, "cannot find STOKE link command. Supply supported.tsv and encoded.tsv")
    command = links[-1]
    with tempfile.TemporaryDirectory(dir=root / "bin") as folder:
        src = Path(folder) / "query.cc"
        src.write_text(source)
        (Path(folder) / "strata-programs").symlink_to(root / "bin/strata-programs", target_is_directory=True)
        executable = Path(folder) / "query"
        command = [str(src) if arg.endswith(("verify.cc", "verify.o")) else str(executable) if arg == target else arg for arg in command]
        subprocess.run([*command, "-I.", "-std=c++14"], cwd=root, check=True)
        lines = subprocess.run([str(executable)], cwd=root, check=True, capture_output=True, text=True).stdout.splitlines()
    return indexed(line for line in lines if re.match(r"^\d+\t", line))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)

    def command(name, fn):
        p = commands.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("--out", type=Path, default=OUT)
        return p

    source = command("extract", extract)
    source.add_argument("--stoke-dir", type=Path, required=True)
    source.add_argument("--supported-tsv", type=Path)
    build = command("build-probes", build_probes)
    build.add_argument("--cc", default="clang-18")
    build.add_argument("--ld", default="ld.lld-18")
    build.add_argument("--only-gen", action="store_true")
    reference = command("probe-reference", probe_reference)
    reference.add_argument("--stoke-bin", type=Path, required=True)
    reference.add_argument("--timeout", type=float, default=10)
    command("freeze", freeze).add_argument("--update-frozen-json", action="store_true")
    scoring = command("score", score)
    for p in (reference, scoring):
        p.add_argument("--jobs", type=int, default=1)
    scoring.add_argument("--limit", type=int)
    command("check", check).add_argument("--live-sample", type=int, default=0)
    args = vars(parser.parse_args())
    fn = args.pop("fn")
    try:
        fn(**args)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
