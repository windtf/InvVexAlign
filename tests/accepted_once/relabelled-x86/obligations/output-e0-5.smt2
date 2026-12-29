; output-e0-5
; after e0, at end: R returns to its caller
; expected: unsat
(set-logic QF_ABV)
(declare-const L.rsp0 (_ BitVec 64))
(declare-const R.rsp0 (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rdi (_ BitVec 64))
(declare-const A (_ BitVec 32))
(declare-const L.rsi (_ BitVec 64))
(declare-const B (_ BitVec 32))
(declare-const L.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.return (_ BitVec 64))
(declare-const L.d (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const R.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.return (_ BitVec 64))
(declare-const R.d (_ BitVec 64))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
; L: stack pointer is 8 modulo 16 at entry
(assert (= (bvand L.rsp0 #x000000000000000f) #x0000000000000008))
; L: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 L.rsp0) (bvule L.rsp0 #xfffffffffffffff7)))
; L: private stack is disjoint from the code image
(assert (or (bvule (bvadd L.rsp0 #x0000000000000008) #x0000000000400000) (bvule #x0000000000403000 (bvadd L.rsp0 #xfffffffffffff000))))
; R: stack pointer is 8 modulo 16 at entry
(assert (= (bvand R.rsp0 #x000000000000000f) #x0000000000000008))
; R: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 R.rsp0) (bvule R.rsp0 #xfffffffffffffff7)))
; R: private stack is disjoint from the code image
(assert (or (bvule (bvadd R.rsp0 #x0000000000000008) #x0000000010000000) (bvule #x0000000010003000 (bvadd R.rsp0 #xfffffffffffff000))))
; always: both functions start from the same public memory
(assert (= L.public R.public))
; always: L.edi = A
(assert (= ((_ extract 31 0) L.rdi) A))
; always: L.esi = B
(assert (= ((_ extract 31 0) L.rsi) B))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; always: R.edi = A
(assert (= ((_ extract 31 0) R.rdi) A))
; always: R.esi = B
(assert (= ((_ extract 31 0) R.rsi) B))
; always: R: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp0 #x0000000000000007)) (select R.stack (bvadd R.rsp0 #x0000000000000006))) (select R.stack (bvadd R.rsp0 #x0000000000000005))) (select R.stack (bvadd R.rsp0 #x0000000000000004))) (select R.stack (bvadd R.rsp0 #x0000000000000003))) (select R.stack (bvadd R.rsp0 #x0000000000000002))) (select R.stack (bvadd R.rsp0 #x0000000000000001))) (select R.stack R.rsp0)) R.return))
; always: R.d = 1
(assert (= R.d #x0000000000000001))
; at entry: L.rsp has its entry value
(assert (= L.rsp L.rsp0))
; at entry: R.rsp has its entry value
(assert (= R.rsp R.rsp0))
; goal: afterwards it is not true that R returns to its caller
(assert (not (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp #x0000000000000007)) (select R.stack (bvadd R.rsp #x0000000000000006))) (select R.stack (bvadd R.rsp #x0000000000000005))) (select R.stack (bvadd R.rsp #x0000000000000004))) (select R.stack (bvadd R.rsp #x0000000000000003))) (select R.stack (bvadd R.rsp #x0000000000000002))) (select R.stack (bvadd R.rsp #x0000000000000001))) (select R.stack R.rsp)) R.return)))
(check-sat)
