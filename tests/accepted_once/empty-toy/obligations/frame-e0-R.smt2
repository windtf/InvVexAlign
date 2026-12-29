; frame-e0-R
; along e0, R changes no public byte outside the buffer
; expected: unsat
(set-logic QF_ABV)
(declare-const B (_ BitVec 64))
(declare-const L.sp (_ BitVec 64))
(declare-const R.sp (_ BitVec 64))
(declare-const L.a (_ BitVec 64))
(declare-const R.a (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const k (_ BitVec 64))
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
(define-fun $3 () (_ BitVec 65) ((_ zero_extend 1) k))
(define-fun $4 () (_ BitVec 64) (bvadd R.a #x0000000000000003))
(define-fun $5 () (_ BitVec 64) (bvadd R.a #x0000000000000002))
(define-fun $6 () (_ BitVec 64) (bvadd R.a #x0000000000000001))
; goal: a byte outside the buffer changed
(assert (and (not (and (bvule $0 $3) (bvule (bvadd $3 #b00000000000000000000000000000000000000000000000000000000000000001) $1))) (not (and (or (not (= k $4)) (= (select R.public $4) #x00)) (or (not (= k $5)) (= (select R.public $5) #x00)) (or (not (= k $6)) (= (select R.public $6) #x00)) (or (not (= k R.a)) (= (select R.public R.a) #x01))))))
(check-sat)
