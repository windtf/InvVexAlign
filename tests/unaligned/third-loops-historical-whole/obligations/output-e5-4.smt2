; output-e5-4
; after e5, at end: R returns to its caller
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
; invariant of n1: L.rdi + 4*L.rcx = R.rdi + 4*R.rcx
(assert (= (bvadd L.rdi (bvshl L.rcx #x0000000000000002)) (bvadd R.rdi (bvshl R.rcx #x0000000000000002))))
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
; L goes from +0x10 to +0x10
(assert (not (= L.rax (bvadd L.rcx #x0000000000000001))))
; L goes from +0x10 to +0x1b
(assert (= L.rax (bvadd L.rcx #x0000000000000002)))
; R goes from +0x20 to +0x2c
(assert (= ((_ extract 31 0) R.rax) (bvadd ((_ extract 31 0) R.rcx) #x00000002)))
; goal: afterwards it is not true that R returns to its caller
(assert (not (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp #x0000000000000007)) (select R.stack (bvadd R.rsp #x0000000000000006))) (select R.stack (bvadd R.rsp #x0000000000000005))) (select R.stack (bvadd R.rsp #x0000000000000004))) (select R.stack (bvadd R.rsp #x0000000000000003))) (select R.stack (bvadd R.rsp #x0000000000000002))) (select R.stack (bvadd R.rsp #x0000000000000001))) (select R.stack R.rsp)) R.return)))
(check-sat)
