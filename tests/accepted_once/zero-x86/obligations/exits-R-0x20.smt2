; exits-R-0x20
; R's block +0x20 always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const rsi (_ BitVec 64))
(declare-const rcx (_ BitVec 64))
(define-fun $0 () Bool (= ((_ extract 31 0) rsi) (bvadd ((_ extract 31 0) rcx) #x00000002)))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
