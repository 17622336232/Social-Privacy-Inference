# R1 public-completion development runner: implementation record

**Status: implemented for independent root review; no actual fitting, new reader scoring, or experimental gain is claimed.** This is an isolated addition to the previously frozen complete-public-ledger protocol. Existing source, corpus language, target selections, reader inputs/outputs, truth ledgers, protocols and results were not changed.

## Added files

| Role | File | SHA-256 |
|---|---|---|
| Actual ingestion and evaluation entry point | `src/run_recovery_r1_public_completion_development.py` | `4c2bd3ebe499d1c55618deb21a8817900f95d43883bfbefb5f1635cb9e150ccb` |
| New ingestion regression tests | `tests/test_recovery_r1_public_completion_development.py` | `6516a4ebd7984d3cf206c01949980bc2854e4492a0586e8990bd626169d59ba4` |
| Separate fitting/ingestion plan | `design/recovery_r1/PUBLIC_COMPLETION_DEVELOPMENT_RUNNER_V1.md` | `ad031bfacb97a9394ea906d8eb097c311b9b6d4b87fb1a5a2ef54303b7d89441` |

The runner pins the new plan, sixteen existing local source/protocol/freeze files, and its own exact file hash in each prepared manifest. This binds the stated implementation versions; it is not a transitive environment, numerical-library or model-provider attestation.

## What the runner checks

The actual entry point accepts all five R1 development allocations and requires an exact raw-hash reference to their original development manifest. It calls the unchanged original world revalidator for every allocation. That preserves the original three-stage reader finalizer, public query construction, language seal, target selection, independent public-audit join and unchanged minimal truth labels.

Each added world entry binds three closed input inventories and eight artifacts: ledger output/receipt, completion output/receipt, new strong output/receipt, packet and assembly receipt. The new ledger's inherited probability bytes, old execution-receipt hash, upstream execution ID, archive, ontology, queries and every source view must exactly match its retained original strong stage.

The new runner invokes the unchanged `public_pair_completion_r1.finalize` under actual purpose. It requires exact object and byte equality with the retained new packet and assembly receipt. It then verifies that the packet has actual-reader origin, the original fixed queries, and the exact **new matched strong** probability object and execution receipt. The older strong output remains a lineage prerequisite, never the substituted comparison baseline.

Before fitting, all thirty original-plus-added reader execution IDs must be unique across the five worlds and disjoint from every retained author/auditor execution ID. Actor and source identities are also checked for cross-world overlap. These checks validate consistency of recorded identities; they do not authenticate external provider executions.

After both chains and global isolation pass, the runner reuses the unchanged evidence-only computation with its four fixed arms and five outer leave-one-world-out folds. Its internal sentinel is a programming misuse guard, not a security boundary. This new caller supplies that sentinel only after complete manifested revalidation. No new loaded-data actual fitting shortcut is exposed. Held-world truth is excluded from fitting, while evaluation-only public-audit annotations remain outside predictor packets and minimal fit labels.

The output is a new private attempt directory. It preserves the submitted manifest, reconstructed original/new packets and receipts, source bindings, context accounting, twenty fitted fold outputs and every existing score/threshold row when a real run succeeds. An exception records its stage in `FAILED.json`. Existing destinations are refused. Old results are never overwritten or silently relabelled.

## Targeted verification

The following command ran successfully:

```bash
python -m unittest test_recovery_r1_public_completion_development test_recovery_r1_evidence_only_development -v
```

It ran from `research_v9_relation_residual/tests` and finished with **8 tests passed**: six new ingestion tests and two unchanged computational-boundary tests.

| Check | Observed engineering result |
|---|---|
| Full development scope and source pins | Four-world inputs, selection/confirmation allocations and duplicate world identities rejected; current pinned sources matched. |
| Old-parent preservation | Changed output whitespace, changed receipt whitespace, substituted upstream ID and changed common query bytes rejected. |
| New baseline inheritance | A deliberately different literal fixture baseline was inherited; substituting old probabilities or the old receipt rejected. |
| Global execution isolation | Cross-world reader reuse, reuse of another world's author/auditor ID and shared source identity rejected. |
| Original actual chain | The new actual entry point invoked the unchanged original revalidator, which rejected engineering-origin inputs before fitting; submitted manifest and failure stage were preserved. |
| Added actual chain | A narrowly scoped job-read test double allowed inspection of the added finalizer invocation; its subsequent unmodified actual-origin check rejected the fixture before packet writing or fitting. |
| Existing held-world computation | The unchanged fixture test exercised all four arms with only other-world minimal fit labels, full output coverage and no held-world training identity. |
| Existing loaded-data guard | Unvalidated actual loaded-data calls and fixture/actual-origin substitution were rejected before fitting. |

All probabilities, receipts and small worlds used by these tests were explicitly tagged disposable engineering fixtures. The added-finalizer test bypassed only the initial two job reads to inspect which finalizer is called; it did not bypass that finalizer's actual-origin rejection or persist any actual-classified packet. The existing computational test used twelve fixture fits across three disposable worlds; those are not study fits or empirical results.

The first implementation test attempt passed. Its exact three input source files, stdout, stderr and a fixture-only hash manifest were retained privately under `private/corpus_recovery_r1/completion_runner_development/attempt001`. No failed actual run or fabricated actual artifact was created.

## Invocation after review and complete reader sequences

Preparation takes a JSON specification with `original_manifest_path`, `world_path_specs` and `output_path`. Each world path specification contains `allocation`, `world_id`, `reader_jobs` with `ledger`, `completion`, `strong` directories, and `artifacts` with all eight named artifacts. It requires existing complete references and records their exact bytes; preparing a manifest does not certify or execute any reader.

```bash
python src/run_recovery_r1_public_completion_development.py prepare-manifest --spec completion_manifest_spec.json
python src/run_recovery_r1_public_completion_development.py run --manifest completion_manifest.json --output-dir unused_private_run_directory
```

Root must review this new source and plan before actual fitting. All five complete added reader sequences are required for a real run; one completed sequence is insufficient. The isolated tests do not demonstrate successful actual end-to-end ingestion or any improvement. Fifteen added logical reader stages are shared by the comparator and residual; that count does not establish token, latency, continuation/API-call or monetary equality. No unseen-world nonregression, twenty-point gain, online acquisition, real validation, novelty or submission readiness follows from this implementation.
