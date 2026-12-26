---- MODULE InstallLifecycle ----
EXTENDS Naturals

\* Models crash-safe staged install (`stage -> validate -> backup -> promote`)
\* and ownership-verified uninstall with staging restore.
VARIABLES
    targetState,      \* "none" | "node" | "blood" | "partial" | "other"
    backupState,      \* "none" | "node" | "blood"
    stageState,       \* "none" | "partial" | "valid_blood"
    phase,            \* "idle" | "staging" | "backed_up" | "done" | "crashed"
    hadInitialPlugin  \* TRUE iff target existed before install started

vars == <<targetState, backupState, stageState, phase, hadInitialPlugin>>

Init ==
    /\ targetState \in {"node", "other", "none"}
    /\ backupState = "none"
    /\ stageState = "none"
    /\ phase = "idle"
    /\ hadInitialPlugin = (targetState \in {"node", "other"})

StartStage ==
    /\ phase = "idle"
    /\ targetState \in {"node", "none"}
    /\ stageState' = "partial"
    /\ phase' = "staging"
    /\ UNCHANGED <<targetState, backupState, hadInitialPlugin>>

FinishValidateStage ==
    /\ phase = "staging"
    /\ stageState' = "valid_blood"
    /\ UNCHANGED <<targetState, backupState, phase, hadInitialPlugin>>

BackupThenWait ==
    /\ phase = "staging"
    /\ stageState = "valid_blood"
    /\ IF targetState = "node"
       THEN /\ backupState' = "node"
            /\ targetState' = "none"
            /\ phase' = "backed_up"
       ELSE /\ phase' = "backed_up"
            /\ UNCHANGED <<targetState, backupState>>
    /\ UNCHANGED <<stageState, hadInitialPlugin>>

PromoteStage ==
    /\ phase = "backed_up"
    /\ stageState = "valid_blood"
    /\ targetState' = "blood"
    /\ stageState' = "none"
    /\ phase' = "done"
    /\ UNCHANGED <<backupState, hadInitialPlugin>>

Crash ==
    /\ phase \in {"staging", "backed_up"}
    /\ phase' = "crashed"
    /\ IF phase = "staging" THEN stageState' = "none" ELSE UNCHANGED stageState
    /\ UNCHANGED <<targetState, backupState, hadInitialPlugin>>

UninstallRefuseOther ==
    /\ phase = "idle"
    /\ targetState = "other"
    /\ UNCHANGED vars

UninstallRestore ==
    /\ phase = "done"
    /\ targetState = "blood"
    /\ backupState = "node"
    /\ targetState' = "node"
    /\ backupState' = "none"
    /\ phase' = "idle"
    /\ UNCHANGED <<stageState, hadInitialPlugin>>

Next ==
    \/ StartStage
    \/ FinishValidateStage
    \/ BackupThenWait
    \/ PromoteStage
    \/ Crash
    \/ UninstallRefuseOther
    \/ UninstallRestore

Spec == Init /\ [][Next]_vars

\* Even on crash, either target OR backup still holds a complete plugin when one existed initially.
NoPluginLoss ==
    hadInitialPlugin => ~(targetState = "none" /\ backupState = "none")

TargetNeverHalfWrittenOnCrash ==
    targetState # "partial"

NonBloodProtected ==
    (targetState = "other") => (phase = "idle")
====
