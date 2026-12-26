---- MODULE InstallInPlaceCrash ----
EXTENDS Naturals

\* MUTANT (matches pre-fix install.blood): writes directly into target before validating,
\* so a crash mid-install leaves target half-written.
VARIABLES targetState, phase
vars == <<targetState, phase>>

Init == /\ targetState = "none" /\ phase = "idle"

BeginWriteTarget ==
    /\ phase = "idle"
    /\ targetState' = "partial"
    /\ phase' = "writing"

FinishWriteTarget ==
    /\ phase = "writing"
    /\ targetState' = "blood"
    /\ phase' = "done"

Crash ==
    /\ phase = "writing"
    /\ phase' = "crashed"
    /\ UNCHANGED targetState

Next == BeginWriteTarget \/ FinishWriteTarget \/ Crash
Spec == Init /\ [][Next]_vars
TargetNeverHalfWrittenOnCrash == targetState # "partial"
====
