---- MODULE AsyncTrigramOrphanAfterPurge ----
EXTENDS Naturals, FiniteSets

\* MUTANT (pre-fix daemon_state.blood + unguarded drain): omits pending_trigrams discard
\* on purge AND omits sources existence check in drain, leaving orphan trigrams.
VARIABLES sources, trigrams, pending
vars == <<sources, trigrams, pending>>

Init == /\ sources = {} /\ trigrams = {} /\ pending = {}

CtxIndexFast ==
    /\ sources = {}
    /\ trigrams = {}
    /\ pending = {}
    /\ sources' = {1}
    /\ pending' = {1}
    /\ UNCHANGED trigrams

CtxPurgeNoQueueClear ==
    /\ 1 \in sources
    /\ sources' = {}
    /\ trigrams' = {}
    /\ UNCHANGED pending  \* BUG: leaves stale job in pending!

DrainUnguarded ==
    /\ 1 \in pending
    /\ pending' = {}
    /\ trigrams' = {1}    \* BUG: inserts trigram for purged source!
    /\ UNCHANGED sources

Next == CtxIndexFast \/ CtxPurgeNoQueueClear \/ DrainUnguarded
Spec == Init /\ [][Next]_vars

NoOrphanTrigrams == \A t \in trigrams : t \in sources
====
