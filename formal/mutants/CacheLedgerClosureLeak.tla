---- MODULE CacheLedgerClosureLeak ----
EXTENDS Naturals

\* MUTANT: double-counts newC into ttl during RecordSample, breaking ClosureExact.
VARIABLES
    totalInput,
    totalCached,
    totalNew,
    totalComp,
    totalTtl,
    coldTail,
    lastInput,
    reqCount

vars == <<
    totalInput, totalCached, totalNew, totalComp, totalTtl,
    coldTail, lastInput, reqCount
>>

MaxReqs == 3
InputSet == {10, 20, 30}
RawCachedSet == {0, 10, 20, 30}

Init ==
    /\ totalInput = 0
    /\ totalCached = 0
    /\ totalNew = 0
    /\ totalComp = 0
    /\ totalTtl = 0
    /\ coldTail = 0
    /\ lastInput = 0
    /\ reqCount = 0

RecordSampleLeak(inp, rawCached) ==
    /\ reqCount < MaxReqs
    /\ LET
           effCached == IF rawCached < inp THEN rawCached ELSE inp
           missed == inp - effCached
           growth == IF reqCount > 0 /\ inp > lastInput THEN inp - lastInput ELSE 0
           newC == IF missed < growth THEN missed ELSE growth
           rem == missed - newC
           isWarm == effCached * 100 >= inp * 85
           compAdd == IF coldTail > 0 THEN rem ELSE 0
           ttlAdd == (IF coldTail > 0 THEN 0 ELSE rem) + newC
           nextColdTail == IF coldTail > 0 THEN (IF isWarm THEN 0 ELSE coldTail - 1) ELSE 0
       IN
           /\ totalInput' = totalInput + inp
           /\ totalCached' = totalCached + effCached
           /\ totalNew' = totalNew + newC
           /\ totalComp' = totalComp + compAdd
           /\ totalTtl' = totalTtl + ttlAdd
           /\ coldTail' = nextColdTail
           /\ lastInput' = inp
           /\ reqCount' = reqCount + 1

Next ==
    \E inp \in InputSet, rawCached \in RawCachedSet : RecordSampleLeak(inp, rawCached)

Spec == Init /\ [][Next]_vars

ClosureExact == totalInput = totalCached + totalNew + totalComp + totalTtl
====
