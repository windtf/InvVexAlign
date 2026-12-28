#!/bin/bash
# Builds the authors' checker from a clean checkout and lays out the inputs of every case.
#
#   prepare.sh REVISION      inside their image, as user "equivalence"
#
# /binaries holds the pinned images, /work is shared with the host.
set -eu
export PATH="$HOME/checked/bin:$HOME/SageMath:$PATH"
bash /scripts/build.sh "$1" ~/checked

# Each folder gets the code that "stoke extract" makes of the pinned images.
inputs=/work/inputs
rm -rf /work/inputs.new; mkdir -p /work/inputs.new; cd /work/inputs.new
mkdir TSVC paper_example strlen aplas17
extract() { cp "/binaries/$1" "$2.bin"; stoke extract -i "$2.bin" -o "$2" > "$2.extract.log" 2>&1; rm "$2.bin"; }
(cd TSVC && extract tsvc-gcc-O1 baseline && extract tsvc-gcc-O3 gcc && extract tsvc-clang-O3 llvm && cp ~/checked/pldi19/TSVC/rodata .)
(cd paper_example && extract paper_example-gcc-O1 opt1 && cp ~/checked/pldi19/paper_example/testcases .)
(cd strlen && extract strlen-gcc-O1 opt1 && cp ~/checked/pldi19/strlen/testcases.good .)
(cd aplas17 && extract aplas17-gcc-O0 opt0 && extract aplas17-gcc-O1 opt1 && cp ~/checked/pldi19/aplas17/testcases.good .)
rm -rf $inputs; mv /work/inputs.new $inputs
