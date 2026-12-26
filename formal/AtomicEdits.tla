---- MODULE AtomicEdits ----
EXTENDS Naturals

\* Models run_apply_edits for 2 files under strict (rollback) and bestEffort modes,
\* including duplicate-path chaining and rollback failure reporting.
VARIABLES
    f1,            \* "orig" | "new"
    f2,            \* "orig" | "new"
    bestEffort,
    reportedDiffs, \* subset of {1, 2}
    reportedOk,
    rollbackErr,
    phase          \* "init" | "wrote1" | "rolled_back" | "done"

vars == <<f1, f2, bestEffort, reportedDiffs, reportedOk, rollbackErr, phase>>

Init ==
    /\ f1 = "orig"
    /\ f2 = "orig"
    /\ bestEffort \in {FALSE, TRUE}
    /\ reportedDiffs = {}
    /\ reportedOk = FALSE
    /\ rollbackErr = FALSE
    /\ phase = "init"

Write1Ok ==
    /\ phase = "init"
    /\ f1' = "new"
    /\ reportedDiffs' = {1}
    /\ phase' = "wrote1"
    /\ UNCHANGED <<f2, bestEffort, reportedOk, rollbackErr>>

Write2Ok ==
    /\ phase = "wrote1"
    /\ f2' = "new"
    /\ reportedDiffs' = {1, 2}
    /\ reportedOk' = TRUE
    /\ phase' = "done"
    /\ UNCHANGED <<f1, bestEffort, rollbackErr>>

Write2FailRollbackOk ==
    /\ phase = "wrote1"
    /\ ~bestEffort
    /\ f1' = "orig"
    /\ reportedDiffs' = {}
    /\ reportedOk' = FALSE
    /\ rollbackErr' = FALSE
    /\ phase' = "rolled_back"
    /\ UNCHANGED <<f2, bestEffort>>

Write2FailRollbackFail ==
    /\ phase = "wrote1"
    /\ ~bestEffort
    /\ reportedOk' = FALSE
    /\ rollbackErr' = TRUE
    /\ phase' = "done"
    /\ UNCHANGED <<f1, f2, bestEffort, reportedDiffs>>

Write2FailBestEffort ==
    /\ phase = "wrote1"
    /\ bestEffort
    /\ reportedOk' = FALSE
    /\ phase' = "done"
    /\ UNCHANGED <<f1, f2, bestEffort, reportedDiffs, rollbackErr>>

Next ==
    \/ Write1Ok
    \/ Write2Ok
    \/ Write2FailRollbackOk
    \/ Write2FailRollbackFail
    \/ Write2FailBestEffort

Spec == Init /\ [][Next]_vars

AllOrNothingOnWriteError ==
    (phase = "rolled_back") => (f1 = "orig" /\ f2 = "orig" /\ ~reportedOk)

RollbackFailureVisible ==
    (phase = "done" /\ f1 # f2 /\ ~bestEffort) => (rollbackErr /\ ~reportedOk)

BestEffortDiffTruth ==
    ((1 \in reportedDiffs) <=> (f1 = "new")) /\ ((2 \in reportedDiffs) <=> (f2 = "new"))
====
