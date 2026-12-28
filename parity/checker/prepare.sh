#!/bin/bash
# Builds the authors' checker from a clean checkout and lays out the inputs of every case.
#
#   prepare.sh REVISION      inside their image, as user "equivalence"
#
# /binaries holds the pinned images, /work is shared with the host. The checkout is
# made anew from the repository in the image, so no file that was changed or built
# there can slip in. Only the two solvers come from the image as they are.
set -eu
revision=$1
theirs=~/equivalence-checker
export PATH="$HOME/checked/bin:$HOME/SageMath:$PATH"

checkout() { # FROM TO REVISION: a copy of a repository at one commit, with every object hashed again
  [ -e "$2/.git" ] || { [ ! -d "$2" ] || rmdir "$2"; git clone --quiet --no-hardlinks "$1" "$2"; }
  git -C "$2" checkout --quiet --detach "$3"
  git -C "$2" fsck --full --no-dangling 2>&1 | grep -v '^notice' || true
}

checkout $theirs ~/checked "$revision"
cd ~/checked
for module in cpputil x64asm; do checkout $theirs/src/ext/$module src/ext/$module "$(git rev-parse "HEAD:src/ext/$module")"; done
# What the authors' scripts/docker/user-setup.sh does, in this folder.
[ -L src/ext/z3 ] || { rmdir src/ext/z3; ln -s ~/base/src/ext/z3 src/ext/z3; }
[ -L src/ext/cvc4-1.6 ] || ln -s ~/base/src/ext/cvc4-1.6 src/ext/cvc4-1.6
touch bin/envvars

if [ ! -e .built ]; then
  ./configure.sh && make release NTHREADS="$(nproc)" && touch .built
fi > /work/build.log 2>&1

# The checker calls sage, which translates this file again whenever its own copy is older.
sage --preparse ~/checked/bin/sage_harness.sage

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
