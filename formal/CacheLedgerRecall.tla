---- MODULE CacheLedgerRecall ----
EXTENDS Naturals, FiniteSets

\* Models CacheLedger 4-bucket accounting closure, immutable step_index transcript
\* recall log, and compaction-surviving session_pins.
VARIABLES
    totalInput,
    totalCached,
    totalNew,
    totalComp,
    totalTtl,
    coldTail,
    lastInput,
    reqCount,
    epoch,
    stepLog,        \* [1..MaxReqs -> 0..MaxEpochs+1]; 0 = unwritten, else epoch + 1
    stepOverwrite,
    pins,
    createdPins

vars == <<
    totalInput, totalCached, totalNew, totalComp, totalTtl,
    coldTail, lastInput, reqCount, epoch,
    stepLog, stepOverwrite, pins, createdPins
>>

MaxReqs == 3
MaxEpochs == 2
PinIds == {1, 2}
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
    /\ epoch = 0
    /\ stepLog = [i \in 1..MaxReqs |-> 0]
    /\ stepOverwrite = FALSE
    /\ pins = {}
    /\ createdPins = {}

RecordSample(inp, rawCached) ==
    /\ reqCount < MaxReqs
    /\ LET
           effCached == IF rawCached < inp THEN rawCached ELSE inp
           missed == inp - effCached
           growth == IF reqCount > 0 /\ inp > lastInput THEN inp - lastInput ELSE 0
           newC == IF missed < growth THEN missed ELSE growth
           rem == missed - newC
           isWarm == effCached * 100 >= inp * 85
           compAdd == IF coldTail > 0 THEN rem ELSE 0
           ttlAdd == IF coldTail > 0 THEN 0 ELSE rem
           nextColdTail == IF coldTail > 0 THEN (IF isWarm THEN 0 ELSE coldTail - 1) ELSE 0
           stepIdx == reqCount + 1
       IN
           /\ stepLog[stepIdx] = 0
           /\ stepOverwrite' = (stepOverwrite \/ stepLog[stepIdx] # 0)
           /\ stepLog' = [stepLog EXCEPT ![stepIdx] = epoch + 1]
           /\ totalInput' = totalInput + inp
           /\ totalCached' = totalCached + effCached
           /\ totalNew' = totalNew + newC
           /\ totalComp' = totalComp + compAdd
           /\ totalTtl' = totalTtl + ttlAdd
           /\ coldTail' = nextColdTail
           /\ lastInput' = inp
           /\ reqCount' = reqCount + 1
           /\ UNCHANGED <<epoch, pins, createdPins>>

CreatePin(p) ==
    /\ p \notin createdPins
    /\ pins' = pins \union {p}
    /\ createdPins' = createdPins \union {p}
    /\ UNCHANGED <<totalInput, totalCached, totalNew, totalComp, totalTtl, coldTail, lastInput, reqCount, epoch, stepLog, stepOverwrite>>

Compaction ==
    /\ epoch < MaxEpochs
    /\ epoch' = epoch + 1
    /\ coldTail' = 2
    /\ UNCHANGED <<totalInput, totalCached, totalNew, totalComp, totalTtl, lastInput, reqCount, stepLog, stepOverwrite, pins, createdPins>>

Next ==
    \/ \E inp \in InputSet, rawCached \in RawCachedSet : RecordSample(inp, rawCached)
    \/ \E p \in PinIds : CreatePin(p)
    \/ Compaction

Spec == Init /\ [][Next]_vars

ClosureExact == totalInput = totalCached + totalNew + totalComp + totalTtl
StepIdImmutable == ~stepOverwrite
PinsSurviveCompaction == createdPins \subseteq pins
====
