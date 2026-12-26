---- MODULE ReadGuardStateMachine ----
EXTENDS Naturals

\* Models pre_tool_use (read_dedup + 2-strike soft read_guard),
\* post_tool_use (edit invalidation), and concurrent pre_invocation
\* (atomic CAS compaction anchor delivery).
VARIABLES
    fileVersion,
    dedupVer,
    dedupBypass,
    guardBypass,
    lastDecision,
    prevDecision,
    consecDenies,
    anchorSent,
    anchorCommitted,
    procState

vars == <<fileVersion, dedupVer, dedupBypass, guardBypass, lastDecision, prevDecision, consecDenies, anchorSent, anchorCommitted, procState>>

Procs == {1, 2}

Init ==
    /\ fileVersion = 1
    /\ dedupVer = 0
    /\ dedupBypass = FALSE
    /\ guardBypass = FALSE
    /\ lastDecision = "none"
    /\ prevDecision = "none"
    /\ consecDenies = 0
    /\ anchorSent = 0
    /\ anchorCommitted = FALSE
    /\ procState = [p \in Procs |-> "idle"]

\* Fixed ReadOversized: if read_dedup has bypass_armed=TRUE, consume it and ALLOW immediately.
ReadOversized ==
    \/ /\ dedupVer = fileVersion /\ dedupBypass
       /\ dedupBypass' = FALSE
       /\ prevDecision' = lastDecision
       /\ lastDecision' = "allow"
       /\ consecDenies' = 0
       /\ UNCHANGED <<fileVersion, dedupVer, guardBypass, anchorSent, anchorCommitted, procState>>
    \/ /\ ~(dedupVer = fileVersion /\ dedupBypass)
       /\ dedupVer = fileVersion /\ ~dedupBypass
       /\ dedupBypass' = TRUE
       /\ prevDecision' = lastDecision
       /\ lastDecision' = "deny"
       /\ consecDenies' = consecDenies + 1
       /\ UNCHANGED <<fileVersion, dedupVer, guardBypass, anchorSent, anchorCommitted, procState>>
    \/ /\ ~(dedupVer = fileVersion)
       /\ IF guardBypass
          THEN /\ guardBypass' = FALSE
               /\ dedupVer' = fileVersion
               /\ dedupBypass' = FALSE
               /\ prevDecision' = lastDecision
               /\ lastDecision' = "allow"
               /\ consecDenies' = 0
          ELSE /\ guardBypass' = TRUE
               /\ dedupVer' = dedupVer
               /\ dedupBypass' = dedupBypass
               /\ prevDecision' = lastDecision
               /\ lastDecision' = "deny"
               /\ consecDenies' = consecDenies + 1
       /\ UNCHANGED <<fileVersion, anchorSent, anchorCommitted, procState>>

EditFile ==
    /\ fileVersion < 3
    /\ fileVersion' = fileVersion + 1
    /\ dedupVer' = 0
    /\ dedupBypass' = FALSE
    /\ guardBypass' = FALSE
    /\ prevDecision' = lastDecision
    /\ lastDecision' = "allow"
    /\ consecDenies' = 0
    /\ UNCHANGED <<anchorSent, anchorCommitted, procState>>

\* Atomic transaction_immediate CAS for PreInvocation compaction anchor.
PreInvocationCAS(p) ==
    /\ procState[p] = "idle"
    /\ IF ~anchorCommitted
       THEN /\ anchorCommitted' = TRUE
            /\ anchorSent' = anchorSent + 1
            /\ procState' = [procState EXCEPT ![p] = "done"]
       ELSE /\ procState' = [procState EXCEPT ![p] = "done"]
            /\ UNCHANGED <<anchorCommitted, anchorSent>>
    /\ UNCHANGED <<fileVersion, dedupVer, dedupBypass, guardBypass, lastDecision, prevDecision, consecDenies>>

Next ==
    \/ ReadOversized
    \/ EditFile
    \/ \E p \in Procs : PreInvocationCAS(p)

Spec == Init /\ [][Next]_vars

SoftGuardNoThreeStrikeLockout == consecDenies <= 1
NoStaleDedupAfterEdit == (dedupVer = 0 \/ dedupVer = fileVersion)
CompactionAnchorAtMostOnce == anchorSent <= 1
====
