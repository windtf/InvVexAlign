#!/bin/bash
# quiet.sh REVISION BASE FOLDER EXTRA JOBS...: a clean run in which the jobs follow each other, so that no job slows another one down.
# Each JOBS is one word, with commas between the jobs that belong together. The last call finds a record of every job, and writes the summary.
here=$(cd "$(dirname "$0")" && pwd)
revision=$1 base=$2 folder=$3 extra=$4
shift 4
for jobs in "$@"; do
  python3 "$here/clean_run.py" "$revision" "$base" "$folder" --extra "$extra" --only ${jobs//,/ }
done
python3 "$here/clean_run.py" "$revision" "$base" "$folder" --extra "$extra"
