# The two replay commands of the follow-up, on every file of each history that it describes, once with the reviewed commit
# and once with this one. Both read the same bundles. Each command is a process of its own, with its own output and exit
# status. Run it in the root of a checkout, after `make setup`. OLD= names the reviewed commit.
set +e
OLD=${OLD:-f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f}
CASE=tests/contradiction/next-number.toml
WORK=$(mktemp -d)
ROOT=$PWD
PYTHON=${PYTHON:-$ROOT/.venv/bin/python}
export PYTHONDONTWRITEBYTECODE=1 PATH=$WORK/bin:$PATH
wrong=0
mkdir -p "$WORK/old" "$WORK/bin"
git archive "$OLD" | tar -x -C "$WORK/old"
printf '#!/bin/sh\nexec "%s" -m invexalign.cli "$@"\n' "$PYTHON" > "$WORK/bin/aligncheck"
chmod +x "$WORK/bin/aligncheck"

cat > "$WORK/history.py" <<'PYTHON'
"""Put a history together from genuine witnesses, list it in result.json as the tool would, and renew the manifest. It uses nothing of the tool."""
import copy, hashlib, json, pathlib, shutil, sys

title, genuine, other, target = sys.argv[1], *map(pathlib.Path, sys.argv[2:5])
first, second = (json.loads((folder / "counterexample.json").read_text()) for folder in (genuine, other))


def row(saved, engine, side):
    [found] = [r for r in saved["replayed on"] if (r["engine"], r["side"]) == (engine, side)]
    return found


def in_doubt(saved, because):
    saved |= {"confirmed": False, "not confirmed because": because}
    saved.pop("still open", None)
    return saved


def skipped(saved, *sides):
    saved = copy.deepcopy(saved) | {"test": "another-name"}
    for side in sides:
        for engine in ("unicorn", "native"):
            here = row(saved, engine, side)
            kept = {name: here[name] for name in ("engine", "side", "independent")}
            here.clear()
            here |= kept | {"result": "skipped", "detail": "it is not installed"}
    return in_doubt(saved, f"no independent engine has run the {sides[0]} function (unicorn was skipped, it is not installed; native was skipped, it is not installed)")


def conflict(saved):
    saved = copy.deepcopy(saved)
    here = row(saved, "native", "left")
    then = here["output"]["return value"]
    now = here["output"]["return value"] = hex(int(then, 16) ^ 1)
    here |= {"result": "disagrees", "detail": f"the return value is {then} when lifted and {now} here"}
    return in_doubt(saved, f"the lifted code and native disagree about the left function: {here['detail']}")


def flipped(saved):
    output = row(saved, "native", "left")["output"]
    output["return value"] = hex(int(output["return value"], 16) ^ 1)
    return saved


files = {
    "A5a": (conflict(first), skipped(first, "left", "right")),
    "A5a, control: another input": (conflict(first), skipped(second, "left", "right")),
    "A5b, control: the bit as it was": (first, skipped(first, "right")),
    "A5b": (first, flipped(skipped(first, "right"))),
    "control: a conflict next to a claim on record": (first, conflict(first) | {"test": "another-name"}),
    "control: every engine was skipped in the other file": (first, skipped(first, "left", "right")),
}[title]
shutil.copytree(genuine, target)
result, listed = json.loads((target / "result.json").read_text()), []
for name, saved in zip(("counterexample.json", "unconfirmed-1.json"), files):
    (target / name).write_text(json.dumps(saved | {"replay": f"aligncheck replay {name}"}, indent=1) + "\n")
    if not saved["confirmed"]:
        rows = saved["replayed on"]
        listed.append({"file": name, "test": saved["test"], "conflict": any(r["result"] == "disagrees" for r in rows), "because": saved["not confirmed because"]})
    told = [f"{r['engine']} {r['side']} {r['result']}" + (f" {r['output']['return value']}" if "output" in r else "") for r in saved["replayed on"]]
    print(f"{name}: test {saved['test']}, P = {saved['inputs']['P']}, word {saved['contents']['word']}, confirmed {saved['confirmed']}")
    print(f"    declared outputs: left {saved['left']['output']}, right {saved['right']['output']}")
    print(f"    rows: {'; '.join(told)}")
result["unconfirmed"] = listed
if not files[0]["confirmed"]:
    result |= {"verdict": "UNKNOWN", "kind": "replay", "reason": f"{result['reason']} when lifted, but {listed[0]['because']}"}
    for claim in result["claims"]:
        claim["status"] = "not proved"
print(f"result.json: verdict {result['verdict']}, unconfirmed {json.dumps(listed)}")
(target / "result.json").write_text(json.dumps(result, indent=1) + "\n")
manifest = json.loads((target / "manifest.json").read_text())
manifest["files"] = {p.relative_to(target).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(target.rglob("*")) if p.is_file() and p.name != "manifest.json"}
(target / "manifest.json").write_text(json.dumps(manifest))
PYTHON

cat > "$WORK/starts.py" <<'PYTHON'
"""The manifest, and the state in which each function starts, for both files of a bundle. This part uses the reader of the tool."""
import hashlib, json, pathlib, sys
from invexalign.bundle import damaged, load_json, read
from invexalign.replay import _sample
from invexalign.traces import FLAGS, prepare, same_start

folder = pathlib.Path(sys.argv[1])
bundle, samples = read(folder), {}
print(f"files that the manifest does not describe: {damaged(folder)}")
for name in bundle.examples:
    samples[name] = _sample(bundle, load_json(folder / name))
    for side, party in zip(("left", "right"), bundle.problem.parties):
        state = prepare(bundle.problem, party, samples[name])
        memory = [[place, first, bytes(state.memory[place][a] for a in range(first, end)).hex()] for place in sorted(state.layout) for first, end, _ in state.layout[place]]
        registers = sorted([r, v] for r, v in state.registers.items() if r not in FLAGS)
        whole = json.dumps([state.return_address, registers, memory]).encode()
        print(f"start of the {side} function in {name}: rdi {state.registers['rdi']:#x}, return address {state.return_address:#x}, all registers and bytes {hashlib.sha256(whole).hexdigest()}")
print(f"the same start for both functions: {same_start(bundle.problem, *samples.values())}")
PYTHON

one() {  # one REVISION FOLDER EXPECTED COMMAND: run a command with the code of one revision
  echo "[$1] \$ $4"
  (cd "$2" && PYTHONPATH=$2/src bash -c "$4")
  local status=$?
  if [ "$status" = "$3" ]; then echo "[$1] exit status $status"; else echo "[$1] exit status $status, and the review requires $3"; fi
  [ "$1" = this ] && [ "$status" != "$3" ] && wrong=1
  [ "$1" = old ] && [ "$status" != "$3" ] && faults=$((faults + 1))
  echo
}
history() {  # history TITLE STATUS_OF_THE_FIRST_FILE STATUS_OF_THE_SECOND_FILE FAULTS: how the review wants each to end, and how often the reviewed commit ends otherwise
  number=$((number + 1)); faults=0
  export BUNDLE=$WORK/history-$number
  echo "=== $1"
  "$PYTHON" -I "$WORK/history.py" "$1" "$WORK/first" "$WORK/second" "$BUNDLE"
  PYTHONPATH=$ROOT/src "$PYTHON" "$WORK/starts.py" "$BUNDLE"
  (cd "$BUNDLE" && sha256sum counterexample.json unconfirmed-1.json result.json manifest.json) | tee "$WORK/before"
  echo
  for FILE in counterexample.json unconfirmed-1.json; do
    export FILE
    [ "$FILE" = counterexample.json ] && expected=$2 || expected=$3
    echo "--- FILE=$FILE, required exit status: $expected"
    for mode in "" " --native"; do
      one old "$WORK/old" "$expected" 'aligncheck replay "$BUNDLE/$FILE"'"$mode"
      one this "$ROOT" "$expected" 'aligncheck replay "$BUNDLE/$FILE"'"$mode"
    done
  done
  (cd "$BUNDLE" && sha256sum counterexample.json unconfirmed-1.json result.json manifest.json) > "$WORK/after"
  cmp "$WORK/before" "$WORK/after" && echo "all four files are as they were before these commands" || wrong=1
  echo "the reviewed commit ends in another way $faults times, expected $4"
  [ "$faults" = "$4" ] || wrong=1
  table="$table$1: counterexample.json $2, unconfirmed-1.json $3, on the reviewed commit $faults of 4 commands end otherwise
"
  echo
}

echo "[old] is $OLD, the commit that was reviewed: $(cd "$WORK/old" && PYTHONPATH=$WORK/old/src "$PYTHON" -c 'import invexalign.replay as r; print(r.__file__)')"
echo "[this] is $(git rev-parse HEAD): $(PYTHONPATH=$ROOT/src "$PYTHON" -c 'import invexalign.replay as r; print(r.__file__)')"
sha256sum "$CASE" "$WORK/old/src/invexalign/replay.py" src/invexalign/replay.py
"$PYTHON" --version
echo
echo '$ aligncheck verify "$CASE" --out "$WORK/first" --native'
PYTHONPATH=$ROOT/src aligncheck verify "$CASE" --out "$WORK/first" --native
echo "exit status $?, a genuine witness"
echo
echo "The same command, with a native engine that contradicts itself on the first input. So the witness that it writes is about the second one."
PYTHONPATH=$ROOT/src:$ROOT/tests/contradiction INVEXALIGN_CONTRADICT="left first" INVEXALIGN_CONTRADICT_LOG=$WORK/log aligncheck verify "$CASE" --out "$WORK/second" --native
echo "exit status $?"
echo
number=0 table=""
history "A5a" 2 2 2
history "A5a, control: another input" 2 0 0
history "A5b, control: the bit as it was" 0 0 0
history "A5b" 1 1 2
history "control: a conflict next to a claim on record" 1 2 0
history "control: every engine was skipped in the other file" 0 0 0
echo "=== In short"
printf '%s' "$table"
[ "$wrong" = 0 ] && echo "This commit ends every command as the review requires." || echo "SOME COMMAND ENDED IN ANOTHER WAY."
exit $wrong
