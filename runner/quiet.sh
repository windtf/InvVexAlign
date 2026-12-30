#!/bin/bash
# quiet.sh NAME REVISION BASE EXTRA JOBS...: a clean run whose jobs follow each other, detached. Each JOBS is one word, with commas between jobs that belong together. The last call finds a record of every job, and writes the summary.
cd /tmp/work/review2/runner || exit 1; name=$1 revision=$2 base=$3 extra=$4; shift 4
setsid nohup bash -c '
name=$0 revision=$1 base=$2 extra=$3; shift 3
for jobs in "$@"; do
  python3 clean_run.py $revision $base /tmp/work/review2/clean/$name --extra $extra --only ${jobs//,/ }
done
python3 clean_run.py $revision $base /tmp/work/review2/clean/$name --extra $extra' "$name" "$revision" "$base" "$extra" "$@" >> /tmp/work/review2/clean/$name.log 2>&1 &
echo "pid $!"
