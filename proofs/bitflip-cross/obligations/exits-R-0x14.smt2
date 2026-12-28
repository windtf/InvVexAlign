; exits-R-0x14
; R's block +0x14 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const x1 (_ BitVec 64))
(define-fun $0 () Bool (= ((_ extract 31 0) x1) #x00000000))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
