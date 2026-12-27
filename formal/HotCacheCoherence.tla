---- MODULE HotCacheCoherence ----
EXTENDS Naturals, FiniteSets

\* Models single-writer DaemonState in-memory hot_chunks cache coherence with SQLite chunk_bodies.
VARIABLES
    dbSources,      \* set of [id, sess] in SQLite
    hotLoaded,
    hotComplete,
    hotCache,       \* snapshot of dbSources when hotLoaded /\ hotComplete
    lastSearchOk

vars == <<dbSources, hotLoaded, hotComplete, hotCache, lastSearchOk>>

Ids == {1, 2}
Sessions == {1, 2}

Init ==
    /\ dbSources = {}
    /\ hotLoaded = FALSE
    /\ hotComplete = FALSE
    /\ hotCache = {}
    /\ lastSearchOk = TRUE

CtxIndex(id, s) ==
    /\ ~\E r \in dbSources : r.id = id
    /\ dbSources' = dbSources \cup {[id |-> id, sess |-> s]}
    \* Write path always invalidates hot_chunks.
    /\ hotLoaded' = FALSE
    /\ hotComplete' = FALSE
    /\ hotCache' = {}
    /\ UNCHANGED lastSearchOk

CtxPurgeSession(s) ==
    /\ dbSources' = {r \in dbSources : r.sess # s}
    /\ hotLoaded' = FALSE
    /\ hotComplete' = FALSE
    /\ hotCache' = {}
    /\ UNCHANGED lastSearchOk

CtxPurgeAll ==
    /\ dbSources' = {}
    /\ hotLoaded' = FALSE
    /\ hotComplete' = FALSE
    /\ hotCache' = {}
    /\ UNCHANGED lastSearchOk

LazyLoadHot ==
    /\ ~hotLoaded
    /\ hotLoaded' = TRUE
    /\ hotComplete' = TRUE
    /\ hotCache' = dbSources
    /\ UNCHANGED <<dbSources, lastSearchOk>>

CtxSearch ==
    /\ IF hotLoaded /\ hotComplete
       THEN lastSearchOk' = (hotCache = dbSources)
       ELSE lastSearchOk' = TRUE
    /\ UNCHANGED <<dbSources, hotLoaded, hotComplete, hotCache>>

Next ==
    \/ \E id \in Ids, s \in Sessions : CtxIndex(id, s)
    \/ \E s \in Sessions : CtxPurgeSession(s)
    \/ CtxPurgeAll
    \/ LazyLoadHot
    \/ CtxSearch

Spec == Init /\ [][Next]_vars

HotCacheMatchesDbWhenLoaded == (hotLoaded /\ hotComplete) => (hotCache = dbSources)
SearchNeverReturnsStale == lastSearchOk
====
