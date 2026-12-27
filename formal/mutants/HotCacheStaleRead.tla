---- MODULE HotCacheStaleRead ----
EXTENDS Naturals, FiniteSets

\* MUTANT: omits invalidate_hot_chunks() on CtxPurgeSession, allowing hot_chunks search
\* to return purged records that no longer exist in SQLite.
VARIABLES dbSources, hotLoaded, hotCache, lastSearchOk
vars == <<dbSources, hotLoaded, hotCache, lastSearchOk>>

Init ==
    /\ dbSources = {[id |-> 1, sess |-> 1]}
    /\ hotLoaded = TRUE
    /\ hotCache = {[id |-> 1, sess |-> 1]}
    /\ lastSearchOk = TRUE

CtxPurgeSessionNoInvalidate ==
    /\ dbSources # {}
    /\ dbSources' = {}
    /\ UNCHANGED <<hotLoaded, hotCache, lastSearchOk>>  \* BUG: forgot invalidate_hot_chunks!

CtxSearch ==
    /\ lastSearchOk' = (~hotLoaded \/ hotCache = dbSources)
    /\ UNCHANGED <<dbSources, hotLoaded, hotCache>>

Next == CtxPurgeSessionNoInvalidate \/ CtxSearch
Spec == Init /\ [][Next]_vars

SearchNeverReturnsStale == lastSearchOk
====
