---- MODULE KeepaliveDoublePing ----
EXTENDS Naturals

\* MUTANT: omits pendingAck guard in TickPing, allowing duplicate pings before a user turn.
VARIABLES pendingAck, pingsUsed, badPing
vars == <<pendingAck, pingsUsed, badPing>>

Init == /\ pendingAck = FALSE /\ pingsUsed = 0 /\ badPing = FALSE

TickPingNoAckGuard ==
    /\ pingsUsed < 3
    /\ badPing' = (badPing \/ pendingAck)
    /\ pendingAck' = TRUE
    /\ pingsUsed' = pingsUsed + 1

Next == TickPingNoAckGuard
Spec == Init /\ [][Next]_vars

NeverPingIneligible == ~badPing
====
