; output-e0-1
; after e0, at end: the 64-bit return values are equal
; expected: unsat
(set-logic QF_ABV)
(declare-const L.sp (_ BitVec 64))
(declare-const R.sp (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
; L: stack pointer is 0 modulo 16 at entry
(assert (= (bvand L.sp #x000000000000000f) #x0000000000000000))
; L: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 L.sp) (bvule L.sp #xffffffffffffffff)))
; R: stack pointer is 0 modulo 16 at entry
(assert (= (bvand R.sp #x000000000000000f) #x0000000000000000))
; R: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 R.sp) (bvule R.sp #xffffffffffffffff)))
; always: both functions start from the same public memory
(assert (= L.public R.public))
; goal: afterwards it is not true that the 64-bit return values are equal
(assert true)
(check-sat)
