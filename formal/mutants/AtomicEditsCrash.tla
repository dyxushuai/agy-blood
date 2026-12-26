---- MODULE AtomicEditsCrash ----
EXTENDS Naturals

\* NEGATIVE CONTROL / BOUNDARY PROOF:
\* Multi-file POSIX writes have NO kernel multi-file transaction; a hard SIGKILL/power-loss
\* between file 1 write and file 2 write leaves a torn batch on disk (f1="new", f2="orig").
VARIABLES f1, f2, phase
vars == <<f1, f2, phase>>

Init == /\ f1 = "orig" /\ f2 = "orig" /\ phase = "init"
Write1 == /\ phase = "init" /\ f1' = "new" /\ phase' = "wrote1" /\ UNCHANGED f2
Crash == /\ phase = "wrote1" /\ phase' = "crashed" /\ UNCHANGED <<f1, f2>>
Write2 == /\ phase = "wrote1" /\ f2' = "new" /\ phase' = "done" /\ UNCHANGED f1

Next == Write1 \/ Crash \/ Write2
Spec == Init /\ [][Next]_vars
NoTornWriteOnHardCrash == (phase = "crashed") => (f1 = f2)
====
