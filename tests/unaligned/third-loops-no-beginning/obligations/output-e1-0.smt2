; output-e1-0
; after e1, at end: every byte of buffer is equal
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
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
(declare-const L.rcx (_ BitVec 64))
(declare-const L.rax (_ BitVec 64))
(declare-const R.rcx (_ BitVec 64))
(declare-const R.rax (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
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
; always: L.esi = N
(assert (= ((_ extract 31 0) L.rsi) N))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; always: R: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp0 #x0000000000000007)) (select R.stack (bvadd R.rsp0 #x0000000000000006))) (select R.stack (bvadd R.rsp0 #x0000000000000005))) (select R.stack (bvadd R.rsp0 #x0000000000000004))) (select R.stack (bvadd R.rsp0 #x0000000000000003))) (select R.stack (bvadd R.rsp0 #x0000000000000002))) (select R.stack (bvadd R.rsp0 #x0000000000000001))) (select R.stack R.rsp0)) R.return))
; always: R.d = 1
(assert (= R.d #x0000000000000001))
; invariant of n0: L.rsp = L.rsp0
(assert (= L.rsp L.rsp0))
; invariant of n0: R.rsp = R.rsp0
(assert (= R.rsp R.rsp0))
(define-fun $7 () (_ BitVec 64) ((_ zero_extend 32) N))
; invariant of n0: L.rcx < N
(assert (bvult L.rcx $7))
; invariant of n0: L.rax = N
(assert (= L.rax $7))
; invariant of n0: R.rcx = L.rcx + R.rax - N
(assert (= R.rcx (bvsub (bvadd L.rcx R.rax) $7)))
(define-fun $8 () (_ BitVec 64) (bvadd L.rdi (bvshl L.rcx #x0000000000000002)))
(define-fun $9 () (_ BitVec 64) (bvadd R.rdi (bvshl R.rcx #x0000000000000002)))
; invariant of n0: L.rdi + 4*L.rcx = R.rdi + 4*R.rcx
(assert (= $8 $9))
; invariant of n0: R.rcx is even
(assert (= ((_ extract 0 0) R.rcx) #b0))
; invariant of n0: R.rax is even
(assert (= ((_ extract 0 0) R.rax) #b0))
; invariant of n0: R.rsi[31:0] != 0
(assert (not (= ((_ extract 31 0) R.rsi) #x00000000)))
; invariant of n0: R.rsi[0:0] = 0
(assert (= ((_ extract 0 0) R.rsi) #b0))
; invariant of n0: public memory is equal
(assert (= L.public R.public))
; invariant of n0: R.rax <= N
(assert (bvule R.rax $7))
; invariant of n0: R.rdi = B + 4*N - 4*R.rax
(assert (= R.rdi (bvsub (bvadd B (bvshl $7 #x0000000000000002)) (bvshl R.rax #x0000000000000002))))
; invariant of n0: R.rcx < R.rax
(assert (bvult R.rcx R.rax))
; invariant of n0: R.rcx <= L.rcx
(assert (bvule R.rcx L.rcx))
(define-fun $10 () (_ BitVec 64) (bvadd L.rcx #x0000000000000001))
; L goes from +0x10 to +0x10
(assert (not (= L.rax $10)))
; L goes from +0x10 to +0x1b
(assert (= L.rax (bvadd L.rcx #x0000000000000002)))
; R goes from +0x20 to +0x2c
(assert (= ((_ extract 31 0) R.rax) (bvadd ((_ extract 31 0) R.rcx) #x00000002)))
(define-fun $11 () (_ BitVec 64) (bvadd $8 #x0000000000000004))
; layout: shown in output-e1-0-layout
(assert (= (bvadd L.rdi (bvshl $10 #x0000000000000002)) $11))
; layout: shown in output-e1-0-layout
(assert (= $9 $8))
(define-fun $12 () (_ BitVec 65) ((_ zero_extend 1) k))
(define-fun $13 () (_ BitVec 64) (bvadd $8 #x0000000000000007))
(define-fun $14 () Bool (= k $13))
(define-fun $15 () (_ BitVec 64) (bvadd $8 #x0000000000000006))
(define-fun $16 () (_ BitVec 64) (bvadd $8 #x0000000000000005))
(define-fun $17 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $13) (select L.public $15)) (select L.public $16)) (select L.public $11))))
(define-fun $18 () (_ BitVec 64) (bvadd $8 #x0000000000000003))
(define-fun $19 () (_ BitVec 64) (bvadd $8 #x0000000000000002))
(define-fun $20 () (_ BitVec 64) (bvadd $8 #x0000000000000001))
(define-fun $21 () (_ BitVec 64) (bvnot (concat (concat (concat (concat (concat (concat (concat (select R.public $13) (select R.public $15)) (select R.public $16)) (select R.public $11)) (select R.public $18)) (select R.public $19)) (select R.public $20)) (select R.public $8))))
(define-fun $22 () Bool (= k $15))
(define-fun $23 () Bool (= k $16))
(define-fun $24 () Bool (= k $11))
(define-fun $25 () Bool (= k $18))
(define-fun $26 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $18) (select L.public $19)) (select L.public $20)) (select L.public $8))))
(define-fun $27 () Bool (= k $19))
(define-fun $28 () Bool (= k $20))
(define-fun $29 () Bool (= k $8))
; goal: afterwards it is not true that every byte of buffer is equal
(assert (and (bvule $0 $12) (bvule (bvadd $12 #b00000000000000000000000000000000000000000000000000000000000000001) $1) (not (and (or (not $14) (= ((_ extract 31 24) $17) ((_ extract 63 56) $21))) (or (not $22) (= ((_ extract 23 16) $17) ((_ extract 55 48) $21))) (or (not $23) (= ((_ extract 15 8) $17) ((_ extract 47 40) $21))) (or (not $24) (= ((_ extract 7 0) $17) ((_ extract 39 32) $21))) (or (not $25) (= ((_ extract 31 24) $26) ((_ extract 31 24) $21))) (or (not $27) (= ((_ extract 23 16) $26) ((_ extract 23 16) $21))) (or (not $28) (= ((_ extract 15 8) $26) ((_ extract 15 8) $21))) (or (not $29) (= ((_ extract 7 0) $26) ((_ extract 7 0) $21))) (or (= (select L.public k) (select R.public k)) $14 $22 $23 $24 $25 $27 $28 $29)))))
(check-sat)
