#!/bin/bash
# Builds one revision of the authors' checker from a clean checkout.
#
#   build.sh REVISION FOLDER      inside their image, as user "equivalence"
#
# The checkout is made anew from the repository in the image, so no file that was changed or
# built there can slip in. Only the two solvers come from the image as they are.
set -eu
revision=$1 place=$2
theirs=~/equivalence-checker
export PATH="$place/bin:$HOME/SageMath:$PATH"

checkout() { # FROM TO REVISION: a copy of a repository at one commit, with every object hashed again
  [ -e "$2/.git" ] || { [ ! -d "$2" ] || rmdir "$2"; git clone --quiet --no-hardlinks "$1" "$2"; }
  git -C "$2" checkout --quiet --detach "$3"
  git -C "$2" fsck --full --no-dangling 2>&1 | grep -v '^notice' || true
}

checkout $theirs "$place" "$revision"
cd "$place"
for module in cpputil x64asm; do checkout $theirs/src/ext/$module src/ext/$module "$(git rev-parse "HEAD:src/ext/$module")"; done
# What the authors' scripts/docker/user-setup.sh does, in this folder.
[ -L src/ext/z3 ] || { rmdir src/ext/z3; ln -s ~/base/src/ext/z3 src/ext/z3; }
[ -L src/ext/cvc4-1.6 ] || ln -s ~/base/src/ext/cvc4-1.6 src/ext/cvc4-1.6
touch bin/envvars

if [ ! -e .built ]; then
  ./configure.sh && make release NTHREADS="${THREADS:-$(nproc)}" && touch .built
fi > "/work/build-$(basename "$place").log" 2>&1

# The checker calls sage, which translates this file again whenever its own copy is older.
sage --preparse "$place/bin/sage_harness.sage"
