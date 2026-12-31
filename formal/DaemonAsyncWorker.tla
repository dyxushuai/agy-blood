---- MODULE DaemonAsyncWorker ----
EXTENDS Naturals, FiniteSets

\* Models the BoundServer/Exchange daemon with Reactor-owned connection slots,
\* bounded slow-worker queue, FlightTable (flights) ownership + on_close cleanup,
\* DELETE /mcp tombstone, and cross-session edit lock mutual exclusion.
VARIABLES
    fds,            \* slot -> "free" | "active" | "pending" | "detached" | "closed"
    queue,          \* set of in-flight worker job ids (bounded by MaxQ); stays set after disconnect until CompleteSlow
    deletedSids,    \* set of session ids explicitly deleted via DELETE /mcp
    activeSids,     \* set of session ids currently in mcp_sessions
    locks,          \* path -> 0 (free) | session id (1 or 2)
    shutdown

vars == <<fds, queue, deletedSids, activeSids, locks, shutdown>>

Fds == {1, 2}
Sids == {1, 2}
Paths == {1, 2}
MaxQ == 2

Init ==
    /\ fds = [f \in Fds |-> "free"]
    /\ queue = {}
    /\ deletedSids = {}
    /\ activeSids = {1, 2}
    /\ locks = [p \in Paths |-> 0]
    /\ shutdown = FALSE

Accept(f) ==
    /\ ~shutdown
    /\ fds[f] = "free"
    /\ fds' = [fds EXCEPT ![f] = "active"]
    /\ UNCHANGED <<queue, deletedSids, activeSids, locks, shutdown>>

\* Exchange.handle enqueues SlowWorkItem outside Mutex and inserts FlightKind.SlowPost (Outcome.Pull).
OffloadSlow(f, s) ==
    /\ ~shutdown
    /\ fds[f] = "active"
    /\ f \notin queue
    /\ IF Cardinality(queue) < MaxQ
       THEN /\ fds' = [fds EXCEPT ![f] = "pending"]
            /\ queue' = queue \cup {f}
            /\ activeSids' = activeSids \ {s}
            /\ UNCHANGED <<deletedSids, locks, shutdown>>
       ELSE \* Queue full: synchronous fallback via execute_slow_item -> Outcome.Reply.
            /\ fds' = [fds EXCEPT ![f] = "closed"]
            /\ UNCHANGED <<queue, deletedSids, activeSids, locks, shutdown>>

\* Client disconnects mid-flight during SlowPost: on_close removes flight, worker job stays in queue.
DisconnectPending(f) ==
    /\ fds[f] = "pending"
    /\ f \in queue
    /\ fds' = [fds EXCEPT ![f] = "detached"]
    /\ UNCHANGED <<queue, deletedSids, activeSids, locks, shutdown>>

\* Exchange.pull/on_tick drains done_ch -> PullStep.Done/Abort (detached slots simply finish job and close).
CompleteSlow(f, s, keepAlive) ==
    /\ fds[f] \in {"pending", "detached"}
    /\ f \in queue
    /\ queue' = queue \ {f}
    /\ fds' = [fds EXCEPT ![f] = IF fds[f] = "pending" /\ keepAlive /\ ~shutdown THEN "active" ELSE "closed"]
    \* Tombstone guard: never resurrect a session deleted while slow worker was running.
    /\ IF s \notin deletedSids
       THEN activeSids' = activeSids \cup {s}
       ELSE activeSids' = activeSids
    /\ UNCHANGED <<deletedSids, locks, shutdown>>

DeleteSession(s) ==
    /\ deletedSids' = deletedSids \cup {s}
    /\ activeSids' = activeSids \ {s}
    /\ UNCHANGED <<fds, queue, locks, shutdown>>

AcquireLock(p, s) ==
    /\ locks[p] = 0
    /\ locks' = [locks EXCEPT ![p] = s]
    /\ UNCHANGED <<fds, queue, deletedSids, activeSids, shutdown>>

ReleaseLock(p, s) ==
    /\ locks[p] = s
    /\ locks' = [locks EXCEPT ![p] = 0]
    /\ UNCHANGED <<fds, queue, deletedSids, activeSids, shutdown>>

CloseActive(f) ==
    /\ fds[f] = "active"
    /\ fds' = [fds EXCEPT ![f] = "closed"]
    /\ UNCHANGED <<queue, deletedSids, activeSids, locks, shutdown>>

Shutdown ==
    /\ ~shutdown
    /\ shutdown' = TRUE
    /\ fds' = [f \in Fds |-> IF fds[f] = "active" THEN "closed" ELSE fds[f]]
    /\ UNCHANGED <<queue, deletedSids, activeSids, locks>>

Next ==
    \/ \E f \in Fds : Accept(f)
    \/ \E f \in Fds, s \in Sids : OffloadSlow(f, s)
    \/ \E f \in Fds : DisconnectPending(f)
    \/ \E f \in Fds, s \in Sids, k \in {TRUE, FALSE} : CompleteSlow(f, s, k)
    \/ \E s \in Sids : DeleteSession(s)
    \/ \E p \in Paths, s \in Sids : AcquireLock(p, s)
    \/ \E p \in Paths, s \in Sids : ReleaseLock(p, s)
    \/ \E f \in Fds : CloseActive(f)
    \/ Shutdown

Spec == Init /\ [][Next]_vars

FdConservation ==
    /\ \A f \in Fds : fds[f] \in {"free", "active", "pending", "detached", "closed"}
    /\ \A f \in Fds : (f \in queue) <=> (fds[f] \in {"pending", "detached"})

DeletedSessionNeverResurrects ==
    (deletedSids \cap activeSids) = {}

BoundedQueue ==
    Cardinality(queue) <= MaxQ

EditLockMutualExclusion ==
    \A p \in Paths : locks[p] \in {0} \cup Sids
====
