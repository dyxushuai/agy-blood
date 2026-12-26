---
name: verify-invariants
description: Model-check agy-blood's core state-machine invariants (read guard, concurrent compaction anchor, store index/purge, staged install, atomic edits) with everystate TLA+ and negative-control mutants.
---

# Formal invariant verification for agy-blood

Use this skill whenever changes touch read-guard/dedup/anchor logic (`agy/rt/hooks.blood`), indexing/ID generation/purge (`agy/rt/store.blood`), staged install/uninstall (`app/install.blood`), or multi-file edits/rollback (`agy/rt/fast_edit.blood`).

Read every `everystate` result using the pstack `/statechart` skill when interpreting counterexamples or rendering state transitions.

## Coverage map

Sync commit: updated after commit of this consolidation pass (check `git log -1 -- formal/`).

| Spec | Real code covered | Invariants checked | Negative-control mutant |
| --- | --- | --- | --- |
| `formal/ReadGuardStateMachine.tla` | `agy/rt/hooks.blood` (`handle_pre_tool_use`, `handle_post_tool_use`, `handle_pre_invocation`) | `SoftGuardNoThreeStrikeLockout`, `NoStaleDedupAfterEdit`, `CompactionAnchorAtMostOnce` | `formal/mutants/ReadGuardThreeStrike.tla`, `formal/mutants/PreInvocationDoubleAnchor.tla` |
| `formal/StoreIndexPurge.tla` | `agy/rt/store.blood` (`Store.index_content`, `Store.search`, `Store.purge`) | `ReferentialIntegrity`, `DedupCompleteness`, `NoCrossSessionIdCollision`, `ScopeIsolation` | `formal/mutants/StoreIdCollision.tla` |
| `formal/InstallLifecycle.tla` | `app/install.blood` (`cmd_install`, `cmd_uninstall`) | `NoPluginLoss`, `TargetNeverHalfWrittenOnCrash`, `NonBloodProtected` | `formal/mutants/InstallInPlaceCrash.tla` |
| `formal/AtomicEdits.tla` | `agy/rt/fast_edit.blood` (`run_apply_edits`) | `AllOrNothingOnWriteError`, `RollbackFailureVisible`, `BestEffortDiffTruth` | `formal/mutants/AtomicEditsCrash.tla` (POSIX crash boundary) |

## Run command

```sh
for s in formal/*.tla; do everystate -deadlock "$s" || exit 1; done
for m in formal/mutants/*.tla; do
  everystate -deadlock "$m" && { echo "MUTANT UNCAUGHT: $m"; exit 1; }
  rc=$?
  [ "$rc" -eq 12 ] || { echo "UNEXPECTED EXIT $rc for $m"; exit 1; }
done
```

## Interpreting results & bounds

- Every fixed spec must exit `0`; every mutant must exit `12` (safety violation).
- Never weaken an invariant or drop a fault step just to make a spec pass.
- Bounds: `ReadGuardStateMachine` (2 concurrent processes, 3 file versions), `StoreIndexPurge` (2 sessions, 2 worktrees, 2 hashes, same millisecond), `InstallLifecycle` (1 target + 1 backup + 1 stage + crash), `AtomicEdits` (2 files). These prove protocol invariants within the bounded model; multi-file POSIX SIGKILL/power-loss remains a known torn-write boundary documented by `AtomicEditsCrash.tla`.
- Update the sync commit only after confirming each model still describes the real code transitions.
