; output-e3-4
; after e3, at end: R returns to its caller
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
; L goes from +0x10 to +0x1b
(assert (= $0 #x00000001))
; R goes from +0x0 to +0x6
(assert (not (= ((_ extract 0 0) R.rsi) #b0)))
; R goes from +0xe to +0x2c
(assert (= $1 #x00000001))
; goal: afterwards it is not true that R returns to its caller
(assert (not (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp #x0000000000000007)) (select R.stack (bvadd R.rsp #x0000000000000006))) (select R.stack (bvadd R.rsp #x0000000000000005))) (select R.stack (bvadd R.rsp #x0000000000000004))) (select R.stack (bvadd R.rsp #x0000000000000003))) (select R.stack (bvadd R.rsp #x0000000000000002))) (select R.stack (bvadd R.rsp #x0000000000000001))) (select R.stack R.rsp)) R.return)))
(check-sat)
