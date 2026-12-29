; preservation-e1-7
; after e1, at n1: public memory is equal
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
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
(declare-const k (_ BitVec 64))
; always: L.rdi = B
(assert (= L.rdi B))
(define-fun $0 () (_ BitVec 32) ((_ extract 31 0) L.rsi))
; always: L.esi = N
(assert (= $0 N))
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
(define-fun $1 () (_ BitVec 32) ((_ extract 31 0) R.rsi))
; at entry: R.esi = N
(assert (= $1 N))
; at entry: R.rsp has its entry value
(assert (= R.rsp R.rsp0))
; L goes from +0x0 to +0x4
(assert (not (= $0 #x00000000)))
; L goes from +0x10 to +0x10
(assert (not (= $0 #x00000001)))
; R goes from +0x0 to +0x6
(assert (not (= ((_ extract 0 0) R.rsi) #b0)))
; R goes from +0xe to +0x12
(assert (not (= $1 #x00000001)))
; layout: shown in preservation-e1-7-layout
(assert (= R.rdi L.rdi))
(define-fun $2 () (_ BitVec 64) (bvadd L.rdi #x0000000000000003))
(define-fun $3 () Bool (= k $2))
(define-fun $4 () (_ BitVec 64) (bvadd L.rdi #x0000000000000002))
(define-fun $5 () (_ BitVec 64) (bvadd L.rdi #x0000000000000001))
(define-fun $6 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $2) (select L.public $4)) (select L.public $5)) (select L.public L.rdi))))
(define-fun $7 () (_ BitVec 32) (bvnot (concat (concat (concat (select R.public $2) (select R.public $4)) (select R.public $5)) (select R.public L.rdi))))
(define-fun $8 () Bool (= k $4))
(define-fun $9 () Bool (= k $5))
(define-fun $10 () Bool (= k L.rdi))
; goal: afterwards it is not true that public memory is equal
(assert (not (and (or (not $3) (= ((_ extract 31 24) $6) ((_ extract 31 24) $7))) (or (not $8) (= ((_ extract 23 16) $6) ((_ extract 23 16) $7))) (or (not $9) (= ((_ extract 15 8) $6) ((_ extract 15 8) $7))) (or (not $10) (= ((_ extract 7 0) $6) ((_ extract 7 0) $7))) (or (= (select L.public k) (select R.public k)) $3 $8 $9 $10))))
(check-sat)
