; preservation-e4-9
; after e4, at n1: public memory is equal
; expected: unsat
(set-logic QF_ABV)
(declare-const L.rdi (_ BitVec 64))
(declare-const B (_ BitVec 64))
(declare-const L.rsi (_ BitVec 64))
(declare-const N (_ BitVec 32))
(declare-const L.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rsp0 (_ BitVec 64))
(declare-const L.return (_ BitVec 64))
(declare-const L.d (_ BitVec 64))
(declare-const R.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.rsp0 (_ BitVec 64))
(declare-const R.return (_ BitVec 64))
(declare-const R.d (_ BitVec 64))
(declare-const L.rcx (_ BitVec 64))
(declare-const L.rax (_ BitVec 64))
(declare-const R.rcx (_ BitVec 64))
(declare-const R.rax (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const k (_ BitVec 64))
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
(define-fun $0 () (_ BitVec 64) ((_ zero_extend 32) N))
; invariant of n1: L.rcx < N
(assert (bvult L.rcx $0))
; invariant of n1: L.rax = N
(assert (= L.rax $0))
; invariant of n1: R.rcx = L.rcx + R.rax - N
(assert (= R.rcx (bvsub (bvadd L.rcx R.rax) $0)))
(define-fun $1 () (_ BitVec 64) (bvadd L.rdi (bvshl L.rcx #x0000000000000002)))
(define-fun $2 () (_ BitVec 64) (bvadd R.rdi (bvshl R.rcx #x0000000000000002)))
; invariant of n1: L.rdi + 4*L.rcx = R.rdi + 4*R.rcx
(assert (= $1 $2))
; invariant of n1: R.rcx < N
(assert (bvult R.rcx $0))
; invariant of n1: R.rsi[31:0] != 0
(assert (not (= ((_ extract 31 0) R.rsi) #x00000000)))
; invariant of n1: R.rsi[0:0] = 0
(assert (= ((_ extract 0 0) R.rsi) #b0))
; invariant of n1: L.rsp = L.rsp0
(assert (= L.rsp L.rsp0))
; invariant of n1: R.rsp = R.rsp0
(assert (= R.rsp R.rsp0))
; invariant of n1: public memory is equal
(assert (= L.public R.public))
; invariant of n1: R.rax <= N
(assert (bvule R.rax $0))
; invariant of n1: R.rax is even
(assert (= ((_ extract 0 0) R.rax) #b0))
; invariant of n1: R.rcx is even
(assert (= ((_ extract 0 0) R.rcx) #b0))
(define-fun $3 () (_ BitVec 64) (bvadd L.rcx #x0000000000000001))
; L goes from +0x10 to +0x10
(assert (not (= L.rax $3)))
; L goes from +0x10 to +0x10
(assert (not (= L.rax (bvadd L.rcx #x0000000000000002))))
; R goes from +0x20 to +0x20
(assert (not (= ((_ extract 31 0) R.rax) (bvadd ((_ extract 31 0) R.rcx) #x00000002))))
(define-fun $4 () (_ BitVec 64) (bvadd $1 #x0000000000000004))
; layout: shown in preservation-e4-9-layout
(assert (= (bvadd L.rdi (bvshl $3 #x0000000000000002)) $4))
; layout: shown in preservation-e4-9-layout
(assert (= $2 $1))
(define-fun $5 () (_ BitVec 64) (bvadd $1 #x0000000000000007))
(define-fun $6 () Bool (= k $5))
(define-fun $7 () (_ BitVec 64) (bvadd $1 #x0000000000000006))
(define-fun $8 () (_ BitVec 64) (bvadd $1 #x0000000000000005))
(define-fun $9 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $5) (select L.public $7)) (select L.public $8)) (select L.public $4))))
(define-fun $10 () (_ BitVec 64) (bvadd $1 #x0000000000000003))
(define-fun $11 () (_ BitVec 64) (bvadd $1 #x0000000000000002))
(define-fun $12 () (_ BitVec 64) (bvadd $1 #x0000000000000001))
(define-fun $13 () (_ BitVec 64) (bvnot (concat (concat (concat (concat (concat (concat (concat (select R.public $5) (select R.public $7)) (select R.public $8)) (select R.public $4)) (select R.public $10)) (select R.public $11)) (select R.public $12)) (select R.public $1))))
(define-fun $14 () Bool (= k $7))
(define-fun $15 () Bool (= k $8))
(define-fun $16 () Bool (= k $4))
(define-fun $17 () Bool (= k $10))
(define-fun $18 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $10) (select L.public $11)) (select L.public $12)) (select L.public $1))))
(define-fun $19 () Bool (= k $11))
(define-fun $20 () Bool (= k $12))
(define-fun $21 () Bool (= k $1))
; goal: afterwards it is not true that public memory is equal
(assert (not (and (or (not $6) (= ((_ extract 31 24) $9) ((_ extract 63 56) $13))) (or (not $14) (= ((_ extract 23 16) $9) ((_ extract 55 48) $13))) (or (not $15) (= ((_ extract 15 8) $9) ((_ extract 47 40) $13))) (or (not $16) (= ((_ extract 7 0) $9) ((_ extract 39 32) $13))) (or (not $17) (= ((_ extract 31 24) $18) ((_ extract 31 24) $13))) (or (not $19) (= ((_ extract 23 16) $18) ((_ extract 23 16) $13))) (or (not $20) (= ((_ extract 15 8) $18) ((_ extract 15 8) $13))) (or (not $21) (= ((_ extract 7 0) $18) ((_ extract 7 0) $13))) (or (= (select L.public k) (select R.public k)) $6 $14 $15 $16 $17 $19 $20 $21))))
(check-sat)
