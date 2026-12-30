; output-e0-2
; after e0, at end: L returns to its caller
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
; always: L.edi = X
(assert (= ((_ extract 31 0) L.rdi) X))
; always: L.esi = Y
(assert (= ((_ extract 31 0) L.rsi) Y))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; always: R.edi = X
(assert (= ((_ extract 31 0) R.rdi) X))
; always: R.esi = Y
(assert (= ((_ extract 31 0) R.rsi) Y))
; always: R: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp0 #x0000000000000007)) (select R.stack (bvadd R.rsp0 #x0000000000000006))) (select R.stack (bvadd R.rsp0 #x0000000000000005))) (select R.stack (bvadd R.rsp0 #x0000000000000004))) (select R.stack (bvadd R.rsp0 #x0000000000000003))) (select R.stack (bvadd R.rsp0 #x0000000000000002))) (select R.stack (bvadd R.rsp0 #x0000000000000001))) (select R.stack R.rsp0)) R.return))
; always: R.d = 1
(assert (= R.d #x0000000000000001))
; at entry: L.rsp has its entry value
(assert (= L.rsp L.rsp0))
; at entry: R.rsp has its entry value
(assert (= R.rsp R.rsp0))
; goal: afterwards it is not true that L returns to its caller
(assert (not (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp #x0000000000000007)) (select L.stack (bvadd L.rsp #x0000000000000006))) (select L.stack (bvadd L.rsp #x0000000000000005))) (select L.stack (bvadd L.rsp #x0000000000000004))) (select L.stack (bvadd L.rsp #x0000000000000003))) (select L.stack (bvadd L.rsp #x0000000000000002))) (select L.stack (bvadd L.rsp #x0000000000000001))) (select L.stack L.rsp)) L.return)))
(check-sat)
