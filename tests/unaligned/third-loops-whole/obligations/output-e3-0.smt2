; output-e3-0
; after e3, at end: every byte of buffer is equal
; expected: unsat
(set-logic QF_ABV)
(declare-const B (_ BitVec 64))
(declare-const N (_ BitVec 32))
(declare-const L.rsp0 (_ BitVec 64))
(declare-const R.rsp0 (_ BitVec 64))
(declare-const L.rdi (_ BitVec 64))
(declare-const L.rsi (_ BitVec 64))
(declare-const L.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.return (_ BitVec 64))
(declare-const L.d (_ BitVec 64))
(declare-const R.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.return (_ BitVec 64))
(declare-const R.d (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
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
; R: stack pointer is 8 modulo 16 at entry
(assert (= (bvand R.rsp0 #x000000000000000f) #x0000000000000008))
; R: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 R.rsp0) (bvule R.rsp0 #xfffffffffffffff7)))
(define-fun $5 () (_ BitVec 64) (bvadd R.rsp0 #x0000000000000008))
(define-fun $6 () (_ BitVec 64) (bvadd R.rsp0 #xfffffffffffff000))
; R: private stack is disjoint from the code image
(assert (or (bvule $5 #x0000000010000000) (bvule #x0000000010003000 $6)))
; R: buffer is disjoint from the private stack
(assert (or $4 (bvule $1 ((_ zero_extend 1) $6)) (bvule ((_ zero_extend 1) $5) $0)))
; R: buffer is disjoint from the code image
(assert (or $4 (bvule $1 #b00000000000000000000000000000000000010000000000000000000000000000) (bvule #b00000000000000000000000000000000000010000000000000011000000000000 $0)))
; always: L.rdi = B
(assert (= L.rdi B))
(define-fun $7 () (_ BitVec 32) ((_ extract 31 0) L.rsi))
; always: L.esi = N
(assert (= $7 N))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; always: R: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp0 #x0000000000000007)) (select R.stack (bvadd R.rsp0 #x0000000000000006))) (select R.stack (bvadd R.rsp0 #x0000000000000005))) (select R.stack (bvadd R.rsp0 #x0000000000000004))) (select R.stack (bvadd R.rsp0 #x0000000000000003))) (select R.stack (bvadd R.rsp0 #x0000000000000002))) (select R.stack (bvadd R.rsp0 #x0000000000000001))) (select R.stack R.rsp0)) R.return))
; always: R.d = 1
(assert (= R.d #x0000000000000001))
; at entry: both functions start from the same public memory
(assert (= L.public R.public))
; at entry: L.rsp has its entry value
(assert (= L.rsp L.rsp0))
; at entry: R.rdi = B
(assert (= R.rdi B))
(define-fun $8 () (_ BitVec 32) ((_ extract 31 0) R.rsi))
; at entry: R.esi = N
(assert (= $8 N))
; at entry: R.rsp has its entry value
(assert (= R.rsp R.rsp0))
; L goes from +0x0 to +0x4
(assert (not (= $7 #x00000000)))
; L goes from +0x10 to +0x1b
(assert (= $7 #x00000001))
; R goes from +0x0 to +0x6
(assert (not (= ((_ extract 0 0) R.rsi) #b0)))
; R goes from +0xe to +0x2c
(assert (= $8 #x00000001))
; layout: shown in output-e3-0-layout
(assert (= R.rdi L.rdi))
(define-fun $9 () (_ BitVec 65) ((_ zero_extend 1) k))
(define-fun $10 () (_ BitVec 64) (bvadd L.rdi #x0000000000000003))
(define-fun $11 () Bool (= k $10))
(define-fun $12 () (_ BitVec 64) (bvadd L.rdi #x0000000000000002))
(define-fun $13 () (_ BitVec 64) (bvadd L.rdi #x0000000000000001))
(define-fun $14 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $10) (select L.public $12)) (select L.public $13)) (select L.public L.rdi))))
(define-fun $15 () (_ BitVec 32) (bvnot (concat (concat (concat (select R.public $10) (select R.public $12)) (select R.public $13)) (select R.public L.rdi))))
(define-fun $16 () Bool (= k $12))
(define-fun $17 () Bool (= k $13))
(define-fun $18 () Bool (= k L.rdi))
; goal: afterwards it is not true that every byte of buffer is equal
(assert (and (bvule $0 $9) (bvule (bvadd $9 #b00000000000000000000000000000000000000000000000000000000000000001) $1) (not (and (or (not $11) (= ((_ extract 31 24) $14) ((_ extract 31 24) $15))) (or (not $16) (= ((_ extract 23 16) $14) ((_ extract 23 16) $15))) (or (not $17) (= ((_ extract 15 8) $14) ((_ extract 15 8) $15))) (or (not $18) (= ((_ extract 7 0) $14) ((_ extract 7 0) $15))) (or (= (select L.public k) (select R.public k)) $11 $16 $17 $18)))))
(check-sat)
