; entry-admits-0
; the contract allows inputs with a count of zero
; expected: sat
(set-logic QF_ABV)
(declare-const Rdi (_ BitVec 64))
(declare-const L.rsp0 (_ BitVec 64))
(declare-const R.rsp0 (_ BitVec 64))
(declare-const L.rdi (_ BitVec 64))
(declare-const L.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.return (_ BitVec 64))
(declare-const L.d (_ BitVec 64))
(declare-const R.rdi (_ BitVec 64))
(declare-const R.rsi (_ BitVec 64))
(declare-const Rsi (_ BitVec 64))
(declare-const R.stack (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.return (_ BitVec 64))
(declare-const R.d (_ BitVec 64))
(declare-const L.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const R.public (Array (_ BitVec 64) (_ BitVec 8)))
(declare-const L.rsi (_ BitVec 64))
(declare-const L.rdx (_ BitVec 64))
(declare-const Rdx (_ BitVec 64))
(declare-const L.rcx (_ BitVec 64))
(declare-const Rcx (_ BitVec 64))
(declare-const L.rsp (_ BitVec 64))
(declare-const R.rdx (_ BitVec 64))
(declare-const R.rcx (_ BitVec 64))
(declare-const R.rsp (_ BitVec 64))
; contract: count is at most 15
(assert (bvule Rdi #x000000000000000f))
; L: stack pointer is 8 modulo 16 at entry
(assert (= (bvand L.rsp0 #x000000000000000f) #x0000000000000008))
; L: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 L.rsp0) (bvule L.rsp0 #xfffffffffffffff7)))
; L: private stack is disjoint from the code image
(assert (or (bvule (bvadd L.rsp0 #x0000000000000008) #x0000000000600000) (bvule #x0000000000603ef8 (bvadd L.rsp0 #xfffffffffffff000))))
; R: stack pointer is 8 modulo 16 at entry
(assert (= (bvand R.rsp0 #x000000000000000f) #x0000000000000008))
; R: 4096 bytes of private stack below the stack pointer do not wrap
(assert (and (bvule #x0000000000001000 R.rsp0) (bvule R.rsp0 #xfffffffffffffff7)))
; R: private stack is disjoint from the code image
(assert (or (bvule (bvadd R.rsp0 #x0000000000000008) #x0000000000600000) (bvule #x00000000006050b0 (bvadd R.rsp0 #xfffffffffffff000))))
; always: L.rdi = Rdi
(assert (= L.rdi Rdi))
; always: L: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select L.stack (bvadd L.rsp0 #x0000000000000007)) (select L.stack (bvadd L.rsp0 #x0000000000000006))) (select L.stack (bvadd L.rsp0 #x0000000000000005))) (select L.stack (bvadd L.rsp0 #x0000000000000004))) (select L.stack (bvadd L.rsp0 #x0000000000000003))) (select L.stack (bvadd L.rsp0 #x0000000000000002))) (select L.stack (bvadd L.rsp0 #x0000000000000001))) (select L.stack L.rsp0)) L.return))
; always: L.d = 1
(assert (= L.d #x0000000000000001))
; always: R.rdi = Rdi
(assert (= R.rdi Rdi))
; always: R.rsi = Rsi
(assert (= R.rsi Rsi))
; always: R: the return address is on the stack
(assert (= (concat (concat (concat (concat (concat (concat (concat (select R.stack (bvadd R.rsp0 #x0000000000000007)) (select R.stack (bvadd R.rsp0 #x0000000000000006))) (select R.stack (bvadd R.rsp0 #x0000000000000005))) (select R.stack (bvadd R.rsp0 #x0000000000000004))) (select R.stack (bvadd R.rsp0 #x0000000000000003))) (select R.stack (bvadd R.rsp0 #x0000000000000002))) (select R.stack (bvadd R.rsp0 #x0000000000000001))) (select R.stack R.rsp0)) R.return))
; always: R.d = 1
(assert (= R.d #x0000000000000001))
; at entry: both functions start from the same public memory
(assert (= L.public R.public))
; at entry: L.rsi = Rsi
(assert (= L.rsi Rsi))
; at entry: L.rdx = Rdx
(assert (= L.rdx Rdx))
; at entry: L.rcx = Rcx
(assert (= L.rcx Rcx))
; at entry: L.rsp has its entry value
(assert (= L.rsp L.rsp0))
; at entry: R.rdx = Rdx
(assert (= R.rdx Rdx))
; at entry: R.rcx = Rcx
(assert (= R.rcx Rcx))
; at entry: R.rsp has its entry value
(assert (= R.rsp R.rsp0))
; the contract must allow this: a count of zero
(assert (= Rdi #x0000000000000000))
(check-sat)
