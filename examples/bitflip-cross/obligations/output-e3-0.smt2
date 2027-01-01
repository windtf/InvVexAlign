; output-e3-0
; after e3, at end: every byte of buffer is equal
; expected: unsat
(set-logic QF_ABV)
(declare-const B (_ BitVec 64))
(declare-const N (_ BitVec 32))
(declare-const L.rsp0 (_ BitVec 64))
(declare-const R.sp (_ BitVec 64))
(declare-const L.rdi (_ BitVec 64))
(declare-const L.rsi (_ BitVec 64))
(declare-const L.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.return (_ BitVec 64))
(declare-const L.d (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.x0 (_ BitVec 64))
(declare-const R.x1 (_ BitVec 64))
(declare-const k (_ BitVec 64))
; contract: buffer is 4-byte aligned
(assert (= ((_ extract 1 0) B) #b00))
(define-fun $0 () (_ BitVec 65) ((_ zero_extend 1) B))
(define-fun $1 () (_ BitVec 65) (bvadd $0 (bvshl ((_ zero_extend 33) N) #b00000000000000000000000000000000000000000000000000000000000000010)))
; contract: buffer does not wrap around the address space
(assert (bvult $1 #b10000000000000000000000000000000000000000000000000000000000000000))
; L: stack pointer is 8 modulo 16 at entry
(assert (= (bvand L.rsp0 #x000000000000000f) #x0000000000000008))
; L: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 L.rsp0) (bvule L.rsp0 #xfffffffffffffff7)))
(define-fun $2 () (_ BitVec 64) (bvadd L.rsp0 #x0000000000000008))
(define-fun $3 () (_ BitVec 64) (bvadd L.rsp0 #xfffffffffffff000))
; L: private stack is disjoint from the code image
(assert (or (bvule $2 #x0000000000400000) (bvule #x0000000000403000 $3)))
(define-fun $4 () Bool (= $0 $1))
; L: buffer is disjoint from the private stack
(assert (or $4 (bvule $1 ((_ zero_extend 1) $3)) (bvule ((_ zero_extend 1) $2) $0)))
; L: buffer is disjoint from the code image
(assert (or $4 (bvule $1 #b00000000000000000000000000000000000000000010000000000000000000000) (bvule #b00000000000000000000000000000000000000000010000000011000000000000 $0)))
; R: stack pointer is 0 modulo 16 at entry
(assert (= (bvand R.sp #x000000000000000f) #x0000000000000000))
; R: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 R.sp) (bvule R.sp #xffffffffffffffff)))
(define-fun $5 () (_ BitVec 64) (bvadd R.sp #xfffffffffffff000))
; R: private stack is disjoint from the code image
(assert (or (bvule R.sp #x0000000010000000) (bvule #x0000000010021000 $5)))
; R: buffer is disjoint from the private stack
(assert (or $4 (bvule $1 ((_ zero_extend 1) $5)) (bvule ((_ zero_extend 1) R.sp) $0)))
; R: buffer is disjoint from the code image
(assert (or $4 (bvule $1 #b00000000000000000000000000000000000010000000000000000000000000000) (bvule #b00000000000000000000000000000000000010000000000100001000000000000 $0)))
; always: L.rdi = B
(assert (= L.rdi B))
(define-fun $6 () (_ BitVec 32) ((_ extract 31 0) L.rsi))
; always: L.esi = N
(assert (= $6 N))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; at entry: both functions start from the same public memory
(assert (= L.public R.public))
; at entry: L.rsp has its entry value
(assert (= L.rsp L.rsp0))
; at entry: R.x0 = B
(assert (= R.x0 B))
(define-fun $7 () (_ BitVec 32) ((_ extract 31 0) R.x1))
; at entry: R.w1 = N
(assert (= $7 N))
; L goes from +0x0 to +0x4
(assert (not (= $6 #x00000000)))
; L goes from +0x10 to +0x1b
(assert (= $6 #x00000001))
; R goes from +0x0 to +0x4
(assert (not (= ((_ extract 0 0) R.x1) #b0)))
; R goes from +0x14 to +0x2c
(assert (= $7 #x00000001))
(define-fun $8 () (_ BitVec 65) ((_ zero_extend 1) k))
(define-fun $9 () (_ BitVec 64) (bvadd L.rdi #x0000000000000003))
(define-fun $10 () (_ BitVec 64) (bvadd L.rdi #x0000000000000002))
(define-fun $11 () (_ BitVec 64) (bvadd L.rdi #x0000000000000001))
(define-fun $12 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $9) (select L.public $10)) (select L.public $11)) (select L.public L.rdi))))
(define-fun $13 () (_ BitVec 64) (bvadd R.x0 #x0000000000000003))
(define-fun $14 () (_ BitVec 64) (bvadd R.x0 #x0000000000000002))
(define-fun $15 () (_ BitVec 64) (bvadd R.x0 #x0000000000000001))
(define-fun $16 () (_ BitVec 32) (bvnot (concat (concat (concat (select R.public $13) (select R.public $14)) (select R.public $15)) (select R.public R.x0))))
; goal: afterwards it is not true that every byte of buffer is equal
(assert (and (bvule $0 $8) (bvule (bvadd $8 #b00000000000000000000000000000000000000000000000000000000000000001) $1) (not (= (select (store (store (store (store L.public L.rdi ((_ extract 7 0) $12)) $11 ((_ extract 15 8) $12)) $10 ((_ extract 23 16) $12)) $9 ((_ extract 31 24) $12)) k) (select (store (store (store (store R.public R.x0 ((_ extract 7 0) $16)) $15 ((_ extract 15 8) $16)) $14 ((_ extract 23 16) $16)) $13 ((_ extract 31 24) $16)) k)))))
(check-sat)
