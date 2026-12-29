; exits-R-0x0
; R's block +0x0 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const rsi (_ BitVec 64))
(define-fun $0 () Bool (= ((_ extract 31 1) rsi) #b0000000000000000000000000000000))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
