; exits-R-2
; R's block +2 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const r (_ BitVec 64))
(define-fun $0 () Bool (= r #x0000000000000000))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
