#!/bin/bash
# usage: run_case.sh <name> <seconds> <kilobytes>   (inside the image, as user "equivalence")
export PATH="$HOME/equivalence-checker/bin:$HOME/SageMath:$PATH"
name=$1; budget=$2; memory=$3; out=/work/out/$name
mkdir -p $out; cd ~/equivalence-checker/pldi19
case $name in
  paper_example) cd paper_example; source variables
    args=(--strategy ddec --target $TARGET --rewrite $REWRITE --testcases testcases --heap_out --stack_out --live_out "$LIVE_OUTS" --def_in "$DEF_INS" --target_bound $TARGET_BOUND --assume "t_%rsi<268435455&t_%rdi<1152921504606846975") ;;
  strlen) cd strlen; source variables
    args=(--strategy ddec --alias_strategy flat --target $TARGET --rewrite $REWRITE --testcases testcases.good --heap_out --stack_out --live_out "$LIVE_OUTS" --def_in "$DEF_INS" --target_bound $TARGET_BOUND --vector_invariants --training_set_size 200) ;;
  aplas17) cd aplas17; source variables
    args=(--strategy ddec --target $TARGET --rewrite $REWRITE --testcases testcases.good --heap_out --live_out "$LIVE_OUTS" --def_in "$DEF_INS" --target_bound $TARGET_BOUND --rewrite_bound $REWRITE_BOUND --assume "t_%rdi<145&t_%rsp>16777216" --alias_strategy flat) ;;
  *) cd TSVC; kernel=${name%-*}; compiler=${name##*-}
    live="{ %rbx %rsp %rbp %r12 %r13 %r14 %r15 }"; [ $kernel = sum1d ] && live="{ %rax %rbx %rsp %rbp %r12 %r13 %r14 %r15 }"
    tests=testcases/256; [ $kernel = s176 ] && tests=testcases/128
    args=(--strategy ddec --solver z3 --alias_strategy flat --target baseline/$kernel.s --rewrite $compiler/$kernel.s --testcases $tests --vector_invariants --heap_out --max_jumps 129000 --live_out "$live" --def_in "{ %rdi %rsi %rdx %rcx %rbp %rsp %rbx %r12 %r13 %r14 %r15 %xmm0 %xmm1 %xmm2 }" --target_bound 30 --rewrite_bound 30 --assume "(t_%rdi<=15)")
    case $kernel in s000|s1112|s1221|s122|s3251|s351|s452|s453) args+=(--rodata rodata) ;; esac ;;
esac
printf '%q ' stoke_debug_verify "${args[@]}" > $out/command; date -u +%FT%TZ > $out/started
ulimit -v $memory
/usr/bin/time -v -o $out/time timeout $budget stoke_debug_verify "${args[@]}" 2> $out/stderr | tee >(sha256sum | cut -d' ' -f1 > $out/log.sha256) | xz -1 > $out/log.xz
echo "${PIPESTATUS[0]}" > $out/status; date -u +%FT%TZ > $out/finished
