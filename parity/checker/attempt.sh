#!/bin/bash
# Launches the authors' checker once. Runs inside the image, as user "equivalence":
#
#   attempt.sh FOLDER SECONDS KILOBYTES CORE
#
# FOLDER holds "command" (one quoted line), "inputs.sha256" and "files", where the command
# runs. What this script measures goes next to them. "complete" comes last and lists the
# hash of every other record, so a folder without it is a launch that did not end.
set -u
cd "$1" || exit 1
seconds=$2 kilobytes=$3 core=$4
export PATH="$HOME/checked/bin:$HOME/SageMath:$PATH"

now() { date -u +%FT%T.%3NZ; }
inputs() { (cd files && sha256sum --check --strict ../inputs.sha256) > "$1" 2>&1; }
seal() { rm -f out err; sha256sum $(ls | grep -vx files) > .complete && mv .complete complete; exit; }

bash /scripts/identity.sh > identity 2>&1
inputs inputs.before || { echo "the inputs are not the ones that were asked for" > blocked; seal; }

# What the checker itself sees just before it starts, then the checker in the same process.
start='echo $$ > ../pid; cat /proc/self/limits > ../limits; grep Cpus_allowed_list /proc/self/status > ../cpus; exec "$@"'
eval "command=($(cat command))"
mkfifo out err
xz -6 < out > stdout.xz & packing=$!
xz -6 < err > stderr.xz & packing="$packing $!"
now > started
(
  ulimit -c 0 && ulimit -v "$kilobytes" && cd files &&
    exec /usr/bin/time -v -o ../time timeout --kill-after=60 "$seconds" taskset -c "$core" bash -c "$start" checker "${command[@]}"
) > out 2> err &
running=$!

# Every five seconds, what each process of the run uses. The columns are in kilobytes.
(
  echo "second pid name VmPeak VmSize VmHWM VmRSS VmSwap"
  SECONDS=0
  until [ -s pid ] || ! kill -0 $running 2> /dev/null; do sleep 0.1; done
  group=$(ps -o pgid= -p "$(cat pid)" | tr -d ' ')
  echo "$group" > group
  while kill -0 $running 2> /dev/null; do
    for p in $(pgrep -g "$group"); do
      awk -v s=$SECONDS -v p="$p" '{ v[$1] = $2 } END { if ("VmSize:" in v) print s, p, v["Name:"], v["VmPeak:"], v["VmSize:"], v["VmHWM:"], v["VmRSS:"], v["VmSwap:"] }' "/proc/$p/status" 2> /dev/null
    done
    sleep 5
  done
) > memory &

wait $running; echo $? > status
now > finished
# A program that the checker started may outlive it and keep the pipes open.
[ -s group ] && kill -KILL -- "-$(cat group)" 2> /dev/null
wait $packing
wait
inputs inputs.after || echo "the inputs changed during the run" > blocked
seal
