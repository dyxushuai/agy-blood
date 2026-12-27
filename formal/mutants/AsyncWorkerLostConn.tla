---- MODULE AsyncWorkerLostConn ----
EXTENDS Naturals, FiniteSets

\* MUTANT: omits deleted_mcp_sessions tombstone check when a slow worker completes,
\* allowing an explicitly deleted MCP session to resurrect.
VARIABLES deletedSids, activeSids, pending
vars == <<deletedSids, activeSids, pending>>

Init ==
    /\ deletedSids = {}
    /\ activeSids = {1}
    /\ pending = FALSE

Offload ==
    /\ ~pending
    /\ pending' = TRUE
    /\ activeSids' = {}
    /\ UNCHANGED deletedSids

DeleteSession ==
    /\ deletedSids' = {1}
    /\ activeSids' = {}
    /\ UNCHANGED pending

CompleteNoTombstoneCheck ==
    /\ pending
    /\ pending' = FALSE
    /\ activeSids' = activeSids \cup {1}  \* BUG: ignores deletedSids!
    /\ UNCHANGED deletedSids

Next == Offload \/ DeleteSession \/ CompleteNoTombstoneCheck
Spec == Init /\ [][Next]_vars

DeletedSessionNeverResurrects == (deletedSids \cap activeSids) = {}
====
