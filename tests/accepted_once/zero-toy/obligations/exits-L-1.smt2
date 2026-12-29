; exits-L-1
; L's block +1 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const i (_ BitVec 64))
(declare-const n (_ BitVec 64))
(define-fun $0 () Bool (bvult i ((_ zero_extend 32) ((_ extract 31 0) n))))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
