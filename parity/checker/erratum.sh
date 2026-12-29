#!/bin/bash
# Shows the flaw that the authors fixed in April 2020, and that the pinned revision is free of it.
#
#   erratum.sh BEFORE PINNED      inside their image, as user "equivalence"
#
# Their README lists the flaw under "Post Publication Erata": a store did not mark memory as
# changed, so the final comparison of memory compared the two initial memories. BEFORE is the
# last revision that has it. Both builds compare bitflip with a correct version and with one
# that leaves other bytes behind for lengths that no test has. The results go to /work/erratum.
set -eu
out=/work/erratum
mkdir -p $out/inputs
bash /scripts/build.sh "$1" ~/before
bash /scripts/build.sh "$2" ~/checked
cd $out/inputs
cp /scripts/inputs/paper_example/opt1/bitflip.s ~/checked/pldi19/paper_example/testcases .
gcc -nostdlib -static -Wl,-e,bitflip_same,--build-id=none /scripts/erratum/pair.S -o pair.elf
PATH="$HOME/checked/bin:$PATH" stoke extract -i pair.elf -o pair > extract.log 2>&1
for build in before checked; do
  for other in same wrong; do
    log=$out/$build-$other.log
    status=0
    PATH="$HOME/$build/bin:$HOME/SageMath:$PATH" stoke_debug_verify --strategy ddec --target bitflip.s --rewrite pair/bitflip_$other.s \
      --testcases testcases --heap_out --stack_out --live_out '{ }' --def_in '{ %rdi %rsi }' --target_bound 8 \
      --assume 't_%rsi<268435455&t_%rdi<1152921504606846975' > $log 2> $log.errors || status=$?
    echo "$build $(git -C ~/$build rev-parse HEAD) $(sha256sum < ~/$build/bin/stoke_debug_verify | cut -d' ' -f1) $other $status $(grep '^Equivalent: ' $log)"
  done
done | tee $out/results
