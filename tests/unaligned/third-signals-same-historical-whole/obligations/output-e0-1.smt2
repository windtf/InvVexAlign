; output-e0-1
; after e0, at end: the 32-bit return values are equal
; expected: unsat
(set-logic QF_ABV)
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rdi (_ BitVec 64))
(declare-const X (_ BitVec 32))
(declare-const L.rsi (_ BitVec 64))
(declare-const Y (_ BitVec 32))
(declare-const L.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rsp0 (_ BitVec 64))
(declare-const L.return (_ BitVec 64))
(declare-const L.d (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const R.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.rsp0 (_ BitVec 64))
(declare-const R.return (_ BitVec 64))
(declare-const R.d (_ BitVec 64))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
; always: both functions start from the same public memory
(assert (= L.public R.public))
(define-fun $0 () (_ BitVec 32) ((_ extract 31 0) L.rdi))
; always: L.edi = X
(assert (= $0 X))
(define-fun $1 () (_ BitVec 32) ((_ extract 31 0) L.rsi))
; always: L.esi = Y
(assert (= $1 Y))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
(define-fun $2 () (_ BitVec 32) ((_ extract 31 0) R.rdi))
; always: R.edi = X
(assert (= $2 X))
(define-fun $3 () (_ BitVec 32) ((_ extract 31 0) R.rsi))
; always: R.esi = Y
(assert (= $3 Y))
; always: R: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp0 #x0000000000000007)) (select R.stack (bvadd R.rsp0 #x0000000000000006))) (select R.stack (bvadd R.rsp0 #x0000000000000005))) (select R.stack (bvadd R.rsp0 #x0000000000000004))) (select R.stack (bvadd R.rsp0 #x0000000000000003))) (select R.stack (bvadd R.rsp0 #x0000000000000002))) (select R.stack (bvadd R.rsp0 #x0000000000000001))) (select R.stack R.rsp0)) R.return))
; always: R.d = 1
(assert (= R.d #x0000000000000001))
; at entry: L.rsp has its entry value
(assert (= L.rsp L.rsp0))
; at entry: R.rsp has its entry value
(assert (= R.rsp R.rsp0))
(define-fun $4 () Bool (= (bvudiv $0 $1) (bvudiv $2 $3)))
; law: bvudiv of equal operands gives equal results
(assert (or (not (= $0 $2)) (not (= $1 $3)) $4))
; L does not fault at +0x4
(assert (bvult #x00000000 $1))
; R does not fault at +0x6
(assert (bvult #x0000000000000000 ((_ zero_extend 32) $3)))
; goal: afterwards it is not true that the 32-bit return values are equal
(assert (not $4))
(check-sat)
