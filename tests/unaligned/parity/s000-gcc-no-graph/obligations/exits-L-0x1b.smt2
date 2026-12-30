; exits-L-0x1b
; L's block +0x1b always takes an exit that is known
; expected: unsat
(set-logic QF_BV)
(declare-const rax (_ BitVec 64))
(declare-const rcx (_ BitVec 64))
(define-fun $0 () Bool (= (bvadd rax #x0000000000000004) rcx))
; goal: no exit is enabled
(assert (not (or $0 (not $0))))
(check-sat)
