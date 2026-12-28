#!/bin/bash
# Builds the authors' checker and lays out the cases, inside their image, as user "equivalence".
# /binaries holds parity/binaries, /work is shared with the host.
export PATH="$HOME/equivalence-checker/bin:$HOME/SageMath:$PATH"
set -e
cd ~/equivalence-checker
if [ ! -x bin/stoke_debug_verify ] || [ ! -e .built ]; then ./configure.sh; make release NTHREADS=3; touch .built; fi > /work/build.log 2>&1
cd pldi19
for unit in baseline:tsvc-gcc-O1 gcc:tsvc-gcc-O3 llvm:tsvc-clang-O3; do
  cp /binaries/${unit#*:} TSVC/${unit%%:*}.bin; (cd TSVC && rm -rf ${unit%%:*} && stoke extract -i ${unit%%:*}.bin -o ${unit%%:*})
done
(cd TSVC && [ -e testcases/256 ] || make tcgen)
for name in paper_example strlen; do cp /binaries/$name-gcc-O1 $name/opt1bin; (cd $name && rm -rf opt1 && stoke extract -i opt1bin -o opt1); done
for level in 0 1; do cp /binaries/aplas17-gcc-O$level aplas17/opt${level}bin; (cd aplas17 && rm -rf opt$level && stoke extract -i opt${level}bin -o opt$level); done
mkdir -p /work/out
sha256sum TSVC/testcases/* TSVC/rodata paper_example/testcases strlen/testcases.good aplas17/testcases.good > /work/out/inputs.sha256
