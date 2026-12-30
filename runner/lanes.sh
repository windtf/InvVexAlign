#!/bin/bash
# lanes.sh NAME REVISION BASE EXTRA LANE...: run jobs of clean_run.py in lanes next to each other, detached.
# Each LANE is one word: the number of a process to wait for (0 for none), and then the jobs that follow each other, with blanks between them.
# Every call of clean_run.py begins with a clone in the folder work/peek, and ends its use by removing it. So a call holds the lock until that folder has gone.
# The last call finds a record of every job, and writes the summary.
cd "$(dirname "$0")" || exit 1; name=$1 revision=$2 base=$3 extra=$4; shift 4
mkdir -p ../clean
setsid nohup bash -c '
name=$0 revision=$1 base=$2 extra=$3; shift 3
for lane in "$@"; do
  (set -- $lane; before=$1; shift
   while [ $before != 0 ] && [ -d /proc/$before ]; do sleep 1; done
   for job in "$@"; do
     exec 9> ../clean/$name.lock
     flock 9
     while [ -d ../clean/$name/work/peek ]; do sleep 1; done
     (sleep 10; while [ -d ../clean/$name/work/peek ]; do sleep 1; done; flock -u 9) &
     python3 clean_run.py $revision $base ../clean/$name --extra $extra --only $job 9>&-
     exec 9>&-
   done) &
done
wait
python3 clean_run.py $revision $base ../clean/$name --extra $extra' "$name" "$revision" "$base" "$extra" "$@" >> ../clean/$name.log 2>&1 &
echo "pid $!, log $(cd ../clean && pwd)/$name.log"
