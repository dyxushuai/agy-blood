---- MODULE StoreIndexPurge ----
EXTENDS Naturals, FiniteSets

\* Models Store.index_content (collision-free source_id inside transaction_immediate),
\* Store.search (session/worktree scoped), and Store.purge (worktree deletes chunk_bodies & sources).
VARIABLES
    sources,    \* set of [id, sess, wt, hash]
    chunks,     \* set of [sid, sess, wt]
    collision

vars == <<sources, chunks, collision>>

Sessions == {1, 2}
Worktrees == {1, 2}
Hashes == {1, 2}
SameMs == {1} \* worst case: identical wall-clock millisecond

Init ==
    /\ sources = {}
    /\ chunks = {}
    /\ collision = FALSE

\* Fixed source_id incorporates session_id + content hash + timestamp, preventing cross-session PK collision.
Index(s, w, h, ts) ==
    /\ Cardinality(sources) < 4
    /\ IF \E rec \in sources : rec.sess = s /\ rec.hash = h
       THEN UNCHANGED vars
       ELSE LET id == s * 100 + h * 10 + ts
            IN IF \E rec \in sources : rec.id = id
               THEN /\ collision' = TRUE
                    /\ UNCHANGED <<sources, chunks>>
               ELSE /\ sources' = sources \cup {[id |-> id, sess |-> s, wt |-> w, hash |-> h]}
                    /\ chunks' = chunks \cup {[sid |-> id, sess |-> s, wt |-> w]}
                    /\ UNCHANGED collision

PurgeWorktree(w) ==
    /\ sources' = {r \in sources : r.wt # w}
    /\ chunks' = {c \in chunks : c.wt # w}
    /\ UNCHANGED collision

PurgeSession(s) ==
    /\ sources' = {r \in sources : r.sess # s}
    /\ chunks' = {c \in chunks : c.sess # s}
    /\ UNCHANGED collision

Next ==
    \/ \E s \in Sessions, w \in Worktrees, h \in Hashes, ts \in SameMs : Index(s, w, h, ts)
    \/ \E w \in Worktrees : PurgeWorktree(w)
    \/ \E s \in Sessions : PurgeSession(s)

Spec == Init /\ [][Next]_vars

ReferentialIntegrity ==
    \A c \in chunks : \E r \in sources : r.id = c.sid

DedupCompleteness ==
    \A r \in sources : \E c \in chunks : c.sid = r.id

NoCrossSessionIdCollision == ~collision

ScopeIsolation ==
    \A c \in chunks : \E r \in sources : r.id = c.sid /\ r.sess = c.sess /\ r.wt = c.wt
====
