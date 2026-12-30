# The five commands of the third review, exactly as it gives them, on a real witness, on copies with one changed saved
# observation, and on the restored copy. Each command is a process of its own, with its own output and exit status.
set +e
CASE=tests/contradiction/next-number.toml
WORK=$(mktemp -d)
wrong=0
one() {  # one EXPECTED COMMAND
  echo "\$ $2"
  bash -c "$2"
  local status=$?
  echo "exit status $status, expected $1"
  [ "$status" = "$1" ] || wrong=1
  echo
}
five() {  # five TITLE COPY STATUSES...
  echo "=== $1"
  (cd "$2" && sha256sum counterexample.json manifest.json)
  export BUNDLE=$2 CASE
  one "$3" '.venv/bin/python -m invexalign.cli recheck "$BUNDLE" --case "$CASE" --regenerate'
  one "$4" '.venv/bin/python -m invexalign.cli recheck "$BUNDLE" --case "$CASE" --regenerate --native'
  one "$5" '.venv/bin/python -m invexalign.cli replay "$BUNDLE/counterexample.json"'
  one "$6" '.venv/bin/python -m invexalign.cli replay "$BUNDLE/counterexample.json" --native'
  one "$7" 'PYTHONPATH=src python3 -S -m invexalign.cli recheck "$BUNDLE" --case "$CASE"'
}
change() {  # change COPY ENGINE SIDE WHAT: change one saved observation, and renew the digest of its file in the manifest
  python3 -S - "$@" <<'PYTHON'
import hashlib, json, pathlib, sys
copy, engine, side, what = pathlib.Path(sys.argv[1]), *sys.argv[2:]
saved = json.loads((copy / "counterexample.json").read_text())
[row] = [r for r in saved["replayed on"] if (r["engine"], r["side"]) == (engine, side)]
output = row["output"]
if what == "one bit of the return value":
    then = output["return value"]
    output["return value"] = now = hex(int(then, 16) ^ 1)
elif what == "one byte of the buffer":
    then = output["word"]
    output["word"] = now = f"{int(then[:2], 16) ^ 1:02x}{then[2:]}"
else:
    then, now = row.pop("output"), "nothing"
(copy / "counterexample.json").write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
manifest = json.loads((copy / "manifest.json").read_text())
manifest["files"]["counterexample.json"] = hashlib.sha256((copy / "counterexample.json").read_bytes()).hexdigest()
(copy / "manifest.json").write_text(json.dumps(manifest))
print(f"changed: {what} of the row of {engine} for the {side} function, from {then} to {now}. Its label is still {row['result']!r}")
PYTHON
}
export CASE CONTROL=$WORK/control
one 1 '.venv/bin/python -m invexalign.cli verify tests/contradiction/next-number.toml --out "$CONTROL" --native'
sha256sum "$CASE"
python3 -S -c 'import json, sys; saved = json.load(open(sys.argv[1])); print(json.dumps({key: saved[key] for key in ("left", "right", "inputs", "first difference", "replayed on")}, indent=1))' "$CONTROL/counterexample.json"
echo
five "The intact witness" "$CONTROL" 0 0 0 0 2
number=0
while IFS='|' read -r engine side what; do
  number=$((number + 1)); copy=$WORK/copy-$number
  cp -r "$CONTROL" "$copy"
  change "$copy" "$engine" "$side" "$what"
  five "Changed: $what, $engine, $side" "$copy" 1 1 1 1 1
done <<'ROWS'
native|left|one bit of the return value
native|right|one bit of the return value
unicorn|left|one bit of the return value
native|left|one byte of the buffer
native|right|the whole output
ROWS
cp "$CONTROL/counterexample.json" "$CONTROL/manifest.json" "$WORK/copy-1/"
five "The first copy with its original files back" "$WORK/copy-1" 0 0 0 0 2
[ "$wrong" = 0 ] && echo "Every command ended as the review expects." || echo "SOME COMMAND ENDED IN ANOTHER WAY."
exit $wrong
