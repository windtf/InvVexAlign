; exits-R-0
; R's block +0 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const n (_ BitVec 64))
(define-fun $0 () Bool (= (bvand n #x0000000000000001) #x0000000000000001))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
