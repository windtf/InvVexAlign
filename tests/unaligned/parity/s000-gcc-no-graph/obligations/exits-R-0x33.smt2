; exits-R-0x33
; R's block +0x33 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const rcx (_ BitVec 64))
(declare-const rdx (_ BitVec 64))
(define-fun $0 () (_ BitVec 32) ((_ extract 31 0) rcx))
(define-fun $1 () (_ BitVec 32) ((_ extract 31 0) rdx))
(define-fun $2 () Bool (= (bvor (ite (bvult $0 $1) #b1 #b0) (ite (= $0 $1) #b1 #b0)) #b0))
; goal: no exit is enabled
(assert (not (or (not $2) $2)))
(check-sat)
