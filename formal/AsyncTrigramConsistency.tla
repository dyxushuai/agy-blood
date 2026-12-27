---- MODULE AsyncTrigramConsistency ----
EXTENDS Naturals, FiniteSets

\* Models async trigram queue (pending_trigrams) vs ctx_purge / ctx_stats(reset) / ctx_search flush.
VARIABLES
    sources,        \* set of [id, sess]
    trigrams,       \* set of [sid, sess]
    pending,        \* set of [sid, sess]
    lastSearchIds   \* set of ids observed by last flushed search

vars == <<sources, trigrams, pending, lastSearchIds>>

Sessions == {1, 2}
Ids == {1, 2}

Init ==
    /\ sources = {}
    /\ trigrams = {}
    /\ pending = {}
    /\ lastSearchIds = {}

CtxIndexFast(id, s) ==
    /\ ~\E r \in sources : r.id = id
    /\ sources' = sources \cup {[id |-> id, sess |-> s]}
    /\ pending' = pending \cup {[sid |-> id, sess |-> s]}
    /\ UNCHANGED <<trigrams, lastSearchIds>>

DrainOne(id, s) ==
    /\ [sid |-> id, sess |-> s] \in pending
    /\ pending' = pending \ {[sid |-> id, sess |-> s]}
    /\ IF \E r \in sources : r.id = id
       THEN trigrams' = trigrams \cup {[sid |-> id, sess |-> s]}
       ELSE trigrams' = trigrams
    /\ UNCHANGED <<sources, lastSearchIds>>

CtxPurgeAll ==
    /\ sources' = {}
    /\ trigrams' = {}
    /\ pending' = {}
    /\ lastSearchIds' = {}

CtxPurgeSession(s) ==
    /\ sources' = {r \in sources : r.sess # s}
    /\ trigrams' = {t \in trigrams : t.sess # s}
    /\ pending' = {p \in pending : p.sess # s}
    /\ lastSearchIds' = {id \in lastSearchIds : \E r \in sources' : r.id = id}

CtxSearchFlush ==
    /\ trigrams' = trigrams \cup {p \in pending : \E r \in sources : r.id = p.sid}
    /\ pending' = {}
    /\ lastSearchIds' = {t.sid : t \in trigrams'}
    /\ UNCHANGED sources

Next ==
    \/ \E id \in Ids, s \in Sessions : CtxIndexFast(id, s)
    \/ \E id \in Ids, s \in Sessions : DrainOne(id, s)
    \/ CtxPurgeAll
    \/ \E s \in Sessions : CtxPurgeSession(s)
    \/ CtxSearchFlush

Spec == Init /\ [][Next]_vars

NoOrphanTrigrams ==
    \A t \in trigrams : \E r \in sources : r.id = t.sid

SearchNeverReturnsPurged ==
    \A id \in lastSearchIds : \E r \in sources : r.id = id

PendingRefsLiveOrPurgedAll ==
    \A p \in pending : \E r \in sources : r.id = p.sid
====
