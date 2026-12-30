#!/bin/bash
# quiet.sh NAME REVISION BASE EXTRA JOBS...: a clean run whose jobs follow each other, detached. Each JOBS is one word, with commas between jobs that belong together.
# EXTRA is a file in the folder of this script. The records and logs go to clean/NAME beside that folder. The last call finds a record of every job, and writes the summary.
cd "$(dirname "$0")" || exit 1; name=$1 revision=$2 base=$3 extra=$4; shift 4
mkdir -p ../clean
setsid nohup bash -c '
name=$0 revision=$1 base=$2 extra=$3; shift 3
for jobs in "$@"; do
  python3 clean_run.py $revision $base ../clean/$name --extra $extra --only ${jobs//,/ }
done
python3 clean_run.py $revision $base ../clean/$name --extra $extra' "$name" "$revision" "$base" "$extra" "$@" >> ../clean/$name.log 2>&1 &
echo "pid $!, log $(cd ../clean && pwd)/$name.log"
