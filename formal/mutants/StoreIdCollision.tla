---- MODULE StoreIdCollision ----
EXTENDS Naturals, FiniteSets

\* MUTANT (matches pre-fix fts.blood): source_id omits session_id, so two sessions
\* indexing identical content in the same millisecond collide on PRIMARY KEY id.
VARIABLES sources, collision
vars == <<sources, collision>>

Sessions == {1, 2}
Hashes == {1}

Init == /\ sources = {} /\ collision = FALSE

Index(s, h) ==
    IF \E r \in sources : r.sess = s /\ r.hash = h
    THEN UNCHANGED vars
    ELSE LET id == h * 10 + 1  \* omits session_id!
         IN IF \E r \in sources : r.id = id
            THEN /\ collision' = TRUE /\ UNCHANGED sources
            ELSE /\ sources' = sources \cup {[id |-> id, sess |-> s, hash |-> h]} /\ UNCHANGED collision

Next == \E s \in Sessions, h \in Hashes : Index(s, h)
Spec == Init /\ [][Next]_vars
NoCrossSessionIdCollision == ~collision
====
