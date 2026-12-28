#!/bin/bash
# Says what the checker that prepare.sh built is made of. Runs inside the image, as user "equivalence".
# "changed" names a tracked file that differs from the commit, with the hash of what it holds now.
# Two are expected: z3 is a link to the one in the image, and sage writes its own path into a comment.
export PATH="$HOME/checked/bin:$HOME/SageMath:$PATH"
cd ~/checked || exit 1
tree() { # NAME FOLDER
  echo "[$1]"
  echo "revision $(git -C "$2" rev-parse HEAD)"
  export GIT_INDEX_FILE; GIT_INDEX_FILE=$(mktemp -u)
  git -C "$2" read-tree HEAD
  git -C "$2" update-index -q --refresh > /dev/null
  git -C "$2" diff-index --name-status HEAD | while read -r how path; do
    if [ -L "$2/$path" ]; then now="link to $(readlink "$2/$path")"; else now=$(git hash-object "$2/$path" 2>&1); fi
    echo "changed $how $path: $now"
  done
  rm -f "$GIT_INDEX_FILE"; unset GIT_INDEX_FILE
}
tree checker .
tree cpputil src/ext/cpputil
tree x64asm src/ext/x64asm
tree z3 ~/base/src/ext/z3
echo "[configuration]"
cat .stoke_config
echo "[programs]"
bin=bin/stoke_debug_verify
sha256sum $bin bin/stoke_extract bin/tcgen_tsvc bin/sage_harness.sage
ldd $bin | awk '$3 ~ /^\// { print $3 }' | sort | xargs readlink -f | sort -u | xargs sha256sum
sha256sum "$(command -v sage)" /usr/bin/python2
echo "[versions]"
"$bin" --help 2>/dev/null | head -1
echo "z3: $(~/base/src/ext/z3/build/z3 --version)"
echo "cvc4: $(sed -n 's/.*--prefix [^ ]*\/\(cvc4-[0-9.]*\)-build.*/\1/p' src/ext/cvc4-1.6-build/README)"
echo "sage: $(sage --version 2>/dev/null | head -1)"
echo "g++: $(g++-4.9 --version | head -1)"
echo "kernel: $(uname -srm)"
