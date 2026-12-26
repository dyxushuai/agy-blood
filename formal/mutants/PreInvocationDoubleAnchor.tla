---- MODULE PreInvocationDoubleAnchor ----
EXTENDS Naturals

\* Negative-control mutant reproducing non-atomic get_meta + set_meta across
\* two concurrent PreInvocation processes in pre_invocation.blood (aee9e07).
VARIABLES
    anchorCommitted,
    anchorSent,
    procState \* "idle" | "saw_unset" | "done"

vars == <<anchorCommitted, anchorSent, procState>>
Procs == {1, 2}

Init ==
    /\ anchorCommitted = FALSE
    /\ anchorSent = 0
    /\ procState = [p \in Procs |-> "idle"]

ReadUnset(p) ==
    /\ procState[p] = "idle"
    /\ ~anchorCommitted
    /\ procState' = [procState EXCEPT ![p] = "saw_unset"]
    /\ UNCHANGED <<anchorCommitted, anchorSent>>

CommitAndEmit(p) ==
    /\ procState[p] = "saw_unset"
    /\ anchorCommitted' = TRUE
    /\ anchorSent' = anchorSent + 1
    /\ procState' = [procState EXCEPT ![p] = "done"]

Next ==
    \/ \E p \in Procs : ReadUnset(p)
    \/ \E p \in Procs : CommitAndEmit(p)

Spec == Init /\ [][Next]_vars

CompactionAnchorAtMostOnce == anchorSent <= 1
====
