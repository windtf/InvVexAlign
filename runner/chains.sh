#!/bin/bash
# chains.sh NAME REVISION BASE EXTRA PID CHAIN...: after the process PID has ended, run chains of jobs next to each other, detached.
# Each CHAIN is one word of jobs with blanks between them, and these follow each other. So the disk never has to hold all containers at once.
# EXTRA is a file in the folder of this script. The records and logs go to clean/NAME beside that folder.
# LAST= names processes that have to end before the last call as well, such as one that already runs another job of this folder.
# Every call begins with a clone in the same folder, so none begins within ten seconds after another. The last call finds a record of every job, and writes the summary.
cd "$(dirname "$0")" || exit 1; name=$1 revision=$2 base=$3 extra=$4 before=$5; shift 5
mkdir -p ../clean
setsid nohup bash -c '
name=$0 revision=$1 base=$2 extra=$3 before=$4; shift 4
while [ -d /proc/$before ]; do sleep 1; done
for chain in "$@"; do
  (for job in $chain; do
     exec 9> ../clean/$name.lock
     flock 9
     (sleep 10; flock -u 9) &
     python3 clean_run.py $revision $base ../clean/$name --extra $extra --only $job 9>&-
     exec 9>&-
   done) &
done
wait
for one in $LAST; do while [ -d /proc/$one ]; do sleep 1; done; done
python3 clean_run.py $revision $base ../clean/$name --extra $extra' "$name" "$revision" "$base" "$extra" "$before" "$@" >> ../clean/$name.log 2>&1 &
echo "pid $!, log $(cd ../clean && pwd)/$name.log"
