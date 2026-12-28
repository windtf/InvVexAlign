; preservation-e4-5
; after e4, at n1: public memory is equal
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
(declare-const L.rsp (_ BitVec 64))
(declare-const L.rcx (_ BitVec 64))
(declare-const L.rax (_ BitVec 64))
(declare-const R.x1 (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.x0 (_ BitVec 64))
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
; always: L.esi = N
(assert (= ((_ extract 31 0) L.rsi) N))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; invariant of n1: L.rsp = L.rsp0
(assert (= L.rsp L.rsp0))
(define-fun $6 () (_ BitVec 64) ((_ zero_extend 32) N))
; invariant of n1: L.rcx < N
(assert (bvult L.rcx $6))
; invariant of n1: L.rax = N
(assert (= L.rax $6))
; invariant of n1: N + L.rcx = 0 (mod 2)
(assert (= (bvadd ((_ extract 0 0) N) ((_ extract 0 0) L.rcx)) #b0))
(define-fun $7 () (_ BitVec 32) ((_ extract 31 0) R.x1))
; invariant of n1: R.x1 = N - L.rcx (mod 2^32)
(assert (= $7 (bvsub N ((_ extract 31 0) L.rcx))))
; invariant of n1: public memory is equal
(assert (= L.public R.public))
(define-fun $8 () (_ BitVec 64) (bvadd L.rdi (bvshl L.rcx #x0000000000000002)))
; invariant of n1: L.rdi + 4*L.rcx = R.x0
(assert (= $8 R.x0))
(define-fun $9 () (_ BitVec 64) (bvadd L.rcx #x0000000000000001))
; L goes from +0x10 to +0x10
(assert (not (= L.rax $9)))
; L goes from +0x10 to +0x10
(assert (not (= L.rax (bvadd L.rcx #x0000000000000002))))
; R goes from +0x18 to +0x18
(assert (not (= $7 #x00000002)))
(define-fun $10 () (_ BitVec 64) (bvadd $8 #x0000000000000003))
(define-fun $11 () (_ BitVec 64) (bvadd $8 #x0000000000000002))
(define-fun $12 () (_ BitVec 64) (bvadd $8 #x0000000000000001))
(define-fun $13 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $10) (select L.public $11)) (select L.public $12)) (select L.public $8))))
(define-fun $14 () (Array (_ BitVec 64) (_ BitVec 8)) (store (store (store (store L.public $8 ((_ extract 7 0) $13)) $12 ((_ extract 15 8) $13)) $11 ((_ extract 23 16) $13)) $10 ((_ extract 31 24) $13)))
(define-fun $15 () (_ BitVec 64) (bvadd L.rdi (bvshl $9 #x0000000000000002)))
(define-fun $16 () (_ BitVec 64) (bvadd $15 #x0000000000000003))
(define-fun $17 () (_ BitVec 64) (bvadd $15 #x0000000000000002))
(define-fun $18 () (_ BitVec 64) (bvadd $15 #x0000000000000001))
(define-fun $19 () (_ BitVec 32) (bvnot (concat (concat (concat (select $14 $16) (select $14 $17)) (select $14 $18)) (select $14 $15))))
(define-fun $20 () (_ BitVec 64) (bvadd R.x0 #x0000000000000007))
(define-fun $21 () (_ BitVec 64) (bvadd R.x0 #x0000000000000006))
(define-fun $22 () (_ BitVec 64) (bvadd R.x0 #x0000000000000005))
(define-fun $23 () (_ BitVec 64) (bvadd R.x0 #x0000000000000004))
(define-fun $24 () (_ BitVec 64) (bvadd R.x0 #x0000000000000003))
(define-fun $25 () (_ BitVec 64) (bvadd R.x0 #x0000000000000002))
(define-fun $26 () (_ BitVec 64) (bvadd R.x0 #x0000000000000001))
(define-fun $27 () (_ BitVec 64) (bvnot (concat (concat (concat (concat (concat (concat (concat (select R.public $20) (select R.public $21)) (select R.public $22)) (select R.public $23)) (select R.public $24)) (select R.public $25)) (select R.public $26)) (select R.public R.x0))))
; goal: afterwards it is not true that public memory is equal
(assert (not (= (select (store (store (store (store $14 $15 ((_ extract 7 0) $19)) $18 ((_ extract 15 8) $19)) $17 ((_ extract 23 16) $19)) $16 ((_ extract 31 24) $19)) k) (select (store (store (store (store (store (store (store (store R.public R.x0 ((_ extract 7 0) $27)) $26 ((_ extract 15 8) $27)) $25 ((_ extract 23 16) $27)) $24 ((_ extract 31 24) $27)) $23 ((_ extract 39 32) $27)) $22 ((_ extract 47 40) $27)) $21 ((_ extract 55 48) $27)) $20 ((_ extract 63 56) $27)) k))))
(check-sat)
