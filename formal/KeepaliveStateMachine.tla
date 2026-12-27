---- MODULE KeepaliveStateMachine ----
EXTENDS Naturals

\* Models keepalive FSM guards (subagent/running/archived/pending_ack/pings_used/ROI)
\* and SQLite-persisted global + per-session override precedence across restart.
VARIABLES
    isSubagent,
    isRunning,
    isArchived,
    pendingAck,
    pingsUsed,
    globalCfg,      \* "none" | "on" | "off"
    sessionCfg,     \* "none" | "on" | "off"
    persistedGlob,  \* mirrors SQLite meta["keepalive:global"]
    persistedSess,  \* mirrors SQLite meta["keepalive:session:<id>"]
    badPing

vars == <<isSubagent, isRunning, isArchived, pendingAck, pingsUsed, globalCfg, sessionCfg, persistedGlob, persistedSess, badPing>>

MaxPings == 2

EffectiveEnabled ==
    IF sessionCfg # "none" THEN sessionCfg = "on"
    ELSE IF globalCfg # "none" THEN globalCfg = "on"
    ELSE TRUE

Init ==
    /\ isSubagent = FALSE
    /\ isRunning = FALSE
    /\ isArchived = FALSE
    /\ pendingAck = FALSE
    /\ pingsUsed = 0
    /\ globalCfg = "none"
    /\ sessionCfg = "none"
    /\ persistedGlob = "none"
    /\ persistedSess = "none"
    /\ badPing = FALSE

SetGlobal(v) ==
    /\ globalCfg' = v
    /\ persistedGlob' = v
    /\ UNCHANGED <<isSubagent, isRunning, isArchived, pendingAck, pingsUsed, sessionCfg, persistedSess, badPing>>

SetSession(v) ==
    /\ sessionCfg' = v
    /\ persistedSess' = v
    /\ UNCHANGED <<isSubagent, isRunning, isArchived, pendingAck, pingsUsed, globalCfg, persistedGlob, badPing>>

CrashRestart ==
    /\ globalCfg' = persistedGlob
    /\ sessionCfg' = persistedSess
    /\ pendingAck' = FALSE
    /\ UNCHANGED <<isSubagent, isRunning, isArchived, pingsUsed, persistedGlob, persistedSess, badPing>>

MarkSubagent == /\ isSubagent' = TRUE /\ UNCHANGED <<isRunning, isArchived, pendingAck, pingsUsed, globalCfg, sessionCfg, persistedGlob, persistedSess, badPing>>
SetRunning(b) == /\ isRunning' = b /\ UNCHANGED <<isSubagent, isArchived, pendingAck, pingsUsed, globalCfg, sessionCfg, persistedGlob, persistedSess, badPing>>
Archive == /\ isArchived' = TRUE /\ UNCHANGED <<isSubagent, isRunning, pendingAck, pingsUsed, globalCfg, sessionCfg, persistedGlob, persistedSess, badPing>>

UserTurn ==
    /\ pendingAck' = FALSE
    /\ pingsUsed' = 0
    /\ UNCHANGED <<isSubagent, isRunning, isArchived, globalCfg, sessionCfg, persistedGlob, persistedSess, badPing>>

TickPing ==
    /\ EffectiveEnabled
    /\ ~isSubagent
    /\ ~isRunning
    /\ ~isArchived
    /\ ~pendingAck
    /\ pingsUsed < MaxPings
    /\ pendingAck' = TRUE
    /\ pingsUsed' = pingsUsed + 1
    /\ badPing' = (badPing \/ isSubagent \/ isRunning \/ isArchived \/ pendingAck)
    /\ UNCHANGED <<isSubagent, isRunning, isArchived, globalCfg, sessionCfg, persistedGlob, persistedSess>>

Next ==
    \/ \E v \in {"on", "off"} : SetGlobal(v)
    \/ \E v \in {"on", "off"} : SetSession(v)
    \/ CrashRestart
    \/ MarkSubagent
    \/ \E b \in {TRUE, FALSE} : SetRunning(b)
    \/ Archive
    \/ UserTurn
    \/ TickPing

Spec == Init /\ [][Next]_vars

NeverPingIneligible == ~badPing
BoundedPings == pingsUsed <= MaxPings
OverridePersists == (globalCfg = persistedGlob) /\ (sessionCfg = persistedSess)
====
