---- MODULE ReadGuardThreeStrike ----
EXTENDS Naturals

\* MUTANT (matches pre-fix pre_tool_use.blood):
\* 1. read_dedup bypass_armed=TRUE falls through into read_guard (3-strike lockout).
\* 2. Concurrent PreInvocation checks get_meta then set_meta without a transaction (double anchor).
VARIABLES
    fileVersion, dedupVer, dedupBypass, guardBypass,
    lastDecision, consecDenies, anchorSent, anchorCommitted, procState

vars == <<fileVersion, dedupVer, dedupBypass, guardBypass, lastDecision, consecDenies, anchorSent, anchorCommitted, procState>>
Procs == {1, 2}

Init ==
    /\ fileVersion = 1
    /\ dedupVer = 1
    /\ dedupBypass = TRUE   \* user already hit dedup deny once and is retrying
    /\ guardBypass = FALSE  \* read_guard has not been armed yet
    /\ lastDecision = "deny"
    /\ consecDenies = 1
    /\ anchorSent = 0
    /\ anchorCommitted = FALSE
    /\ procState = [p \in Procs |-> "idle"]

\* BUG: dedupBypass falls through into read_guard instead of returning ALLOW immediately!
ReadOversizedFallthrough ==
    /\ dedupVer = fileVersion /\ dedupBypass
    /\ dedupBypass' = FALSE
    /\ IF guardBypass
       THEN /\ guardBypass' = FALSE /\ lastDecision' = "allow" /\ consecDenies' = 0
       ELSE /\ guardBypass' = TRUE  /\ lastDecision' = "deny"  /\ consecDenies' = consecDenies + 1
    /\ UNCHANGED <<fileVersion, dedupVer, anchorSent, anchorCommitted, procState>>

\* BUG: non-atomic check-then-set lets both processes emit compaction anchor.
PreInvocationRead(p) ==
    /\ procState[p] = "idle"
    /\ ~anchorCommitted
    /\ procState' = [procState EXCEPT ![p] = "checked"]
    /\ UNCHANGED <<fileVersion, dedupVer, dedupBypass, guardBypass, lastDecision, consecDenies, anchorSent, anchorCommitted>>

PreInvocationWrite(p) ==
    /\ procState[p] = "checked"
    /\ anchorCommitted' = TRUE
    /\ anchorSent' = anchorSent + 1
    /\ procState' = [procState EXCEPT ![p] = "done"]
    /\ UNCHANGED <<fileVersion, dedupVer, dedupBypass, guardBypass, lastDecision, consecDenies>>

Next ==
    \/ ReadOversizedFallthrough
    \/ \E p \in Procs : PreInvocationRead(p) \/ PreInvocationWrite(p)

Spec == Init /\ [][Next]_vars

SoftGuardNoThreeStrikeLockout == consecDenies <= 1
CompactionAnchorAtMostOnce == anchorSent <= 1
====
