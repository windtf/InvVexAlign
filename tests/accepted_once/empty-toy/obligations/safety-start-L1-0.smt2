; safety-start-L1-0
; L's 4-byte store at +0 stays in the public region on the way from start
; expected: unsat
(set-logic QF_ABV)
(declare-const B (_ BitVec 64))
(declare-const L.sp (_ BitVec 64))
(declare-const R.sp (_ BitVec 64))
(declare-const L.a (_ BitVec 64))
(declare-const R.a (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
; contract: buffer is 4-byte aligned
(assert (= ((_ extract 1 0) B) #b00))
(define-fun $0 () (_ BitVec 65) ((_ zero_extend 1) B))
(define-fun $1 () (_ BitVec 65) (bvadd $0 #b00000000000000000000000000000000000000000000000000000000000001000))
; contract: buffer does not wrap around the address space
(assert (bvult $1 #b10000000000000000000000000000000000000000000000000000000000000000))
; L: stack pointer is 0 modulo 16 at entry
(assert (= (bvand L.sp #x000000000000000f) #x0000000000000000))
; L: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 L.sp) (bvule L.sp #xffffffffffffffff)))
(define-fun $2 () Bool (= $0 $1))
; L: buffer is disjoint from the private stack
(assert (or $2 (bvule $1 ((_ zero_extend 1) (bvadd L.sp #xfffffffffffff000))) (bvule ((_ zero_extend 1) L.sp) $0)))
; R: stack pointer is 0 modulo 16 at entry
(assert (= (bvand R.sp #x000000000000000f) #x0000000000000000))
; R: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 R.sp) (bvule R.sp #xffffffffffffffff)))
; R: buffer is disjoint from the private stack
(assert (or $2 (bvule $1 ((_ zero_extend 1) (bvadd R.sp #xfffffffffffff000))) (bvule ((_ zero_extend 1) R.sp) $0)))
; always: L.a = B
(assert (= L.a B))
; always: R.a = B
(assert (= R.a B))
; at entry: both functions start from the same public memory
(assert (= L.public R.public))
(define-fun $3 () (_ BitVec 65) ((_ zero_extend 1) L.a))
; goal: not so: L's 4-byte store at +0 stays in the public region
(assert (not (and (bvule $0 $3) (bvule (bvadd $3 #b00000000000000000000000000000000000000000000000000000000000000100) $1))))
(check-sat)
