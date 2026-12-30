; exits-L-0x0
; L's block +0x0 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const rdi (_ BitVec 64))
(define-fun $0 () (_ BitVec 64) (bvshl rdi #x0000000000000003))
(define-fun $1 () Bool (= (bvor ((_ extract 31 31) $0) (ite (= ((_ extract 31 0) $0) #x00000000) #b1 #b0)) #b0))
; goal: no exit is enabled
(assert (not (or (not $1) $1)))
(check-sat)
