# Independent review: public-completion development runner

**Decision: PASS_WITH_STATED_STATIC_AND_FIXTURE_SCOPE.** No blocking implementation defect was found in the reviewed version. This is a code and engineering-fixture review before actual fitting; it does not certify a completed five-world experiment or any performance gain. Root must retain its final source freeze before running actual fits.

## Reviewed versions and scope

| File | Raw SHA-256 |
|---|---|
| `src/run_recovery_r1_public_completion_development.py` | `4c2bd3ebe499d1c55618deb21a8817900f95d43883bfbefb5f1635cb9e150ccb` |
| `tests/test_recovery_r1_public_completion_development.py` | `6516a4ebd7984d3cf206c01949980bc2854e4492a0586e8990bd626169d59ba4` |
| `design/recovery_r1/PUBLIC_COMPLETION_DEVELOPMENT_RUNNER_V1.md` | `ad031bfacb97a9394ea906d8eb097c311b9b6d4b87fb1a5a2ef54303b7d89441` |
| `reports/R1_PUBLIC_COMPLETION_RUNNER_IMPLEMENTATION_20261204.md` | `a8d92fbfabb5148e682083c386a4fd54d561a8e8170db767109d77477b33b7ee` |
| New independent regression file, `tests/test_public_completion_runner_review_r1.py` | `3e9fe3d20f5c939422e4c271ad140737585ca1a9152d25701a97b7b335d9ec44` |
| Reused holdout tests, `tests/test_recovery_r1_evidence_only_development.py` | `aef5a2b890b60aba70ce7f696d91861b5a6b235c6ba7602f90c026c816a2844e` |

The reviewer read the complete new runner, implementation tests, fitting plan and implementation report. Critical reused paths inspected include the original `revalidate_actual_world` function and its original-finalizer/audit-join calls, the added `validate_execution` and `finalize` functions, and the complete unchanged evidence-only LOO runner. The review follows those established validators; it is not a new exhaustive review of every transitive corpus, numerical-library or scoring implementation.

No production code, frozen protocol, actual reader input/output, corpus language, target selection, truth ledger or previous result was modified. The independent reviewer added only a separate regression file and this report. No actual study labels or future-world contents were inspected.

## Findings

**Development scope and original chain.** The actual entry point requires exactly `r1_w01` through `r1_w05`, distinct world IDs, a raw-hash-bound original manifest and current pinned sources. It calls the unchanged original world revalidator for every allocation. That call retains the original reader sequence, public construction/selection/seal chain and independent truth-preserving audit join. Selection and confirmation worlds have no accepted allocation path.

**Old-to-new lineage.** The added ledger must share the original strong job's complete public input bytes and inherit its exact probability bytes, execution ID and execution-receipt hash. All three new job inventories and eight retained artifacts are independently raw-hash checked. The added finalizer revalidates distinct stage identities and the exact ledger/completion bytes seen by the new strong reader. Reassembled packet and assembly receipt must match the retained objects and raw bytes.

**Comparison baseline.** The new runner explicitly checks the packet's probability object, canonical prediction commitment and raw receipt commitment against the **new matched strong** output. The older strong output remains an upstream prerequisite. It cannot silently become the new residual comparison baseline through this entry point.

**Separation of worlds, contexts and labels.** All original and added reader execution IDs must be distinct across worlds and disjoint from every recorded author/auditor ID. Public actor and source identities are also checked for overlap. Only after all five chains and this global check pass does the code enter the unchanged computational loop. That loop passes the other four worlds' public packets and minimal fit labels to `fit`; held-world truth and independent public-audit annotations remain evaluation-only. It then predicts from the held public packet. The four arms, default configuration, objective, bounds, regularization and threshold grid are inherited unchanged, with no new selection branch.

**Failure retention.** The entry point refuses an existing attempt directory, preserves the submitted manifest, and records the failing stage. The independent checks below confirm that a late world failure or a late global identity conflict cannot leave a successful validation/summary or trigger fitting and scoring of the already accepted worlds.

## Observed verification

Executed from `research_v9_relation_residual/tests`:

```bash
python -m unittest test_recovery_r1_public_completion_development test_public_completion_runner_review_r1 test_recovery_r1_evidence_only_development -v
```

**10 tests passed:** six implementation ingestion checks, two new independent orchestration checks, and two unchanged computational-boundary checks. The first independent review run passed. Exact test output and reviewed-source copies are retained in `private/corpus_recovery_r1/completion_runner_development/review001`.

The two independent checks exercise specific risks that helper-only tests do not establish:

1. The fifth world's added-chain validation fails after four earlier worlds have returned. The computational loop, candidate fitting and scoring are never called; the manifest and exact failed stage are retained.
2. All five world chains return, but the final global identity check discovers a reader ID reused across worlds. The same no-computation and failure-retention properties hold.

Those checks replace the old/new per-world validators with explicitly marked fixture doubles to isolate orchestration order. They deliberately fail before the computational loop. They do not validate real reader provenance or establish a successful actual execution. They create no actual-classified prediction or successful actual-result receipt. The unchanged origin-guard tests separately invoke the actual finalizers' fixture rejection.

The reused LOO test performs twelve **engineering fixture fits** across three disposable worlds, with four arms and held-world label exclusion. Its fixtures contain no public observations, so this test establishes call/label isolation and output preservation, not the numerical quality of active evidence updates. The two new review tests perform zero fits. Across this review there were zero actual readers, actual study fits or actual study scores.

## Remaining empirical and provenance limits

Successful actual five-world ingestion is still unobserved at this review boundary and remains a required runtime check when all sequences are complete. Hashes and declared context IDs check recorded consistency; they do not authenticate a provider or prove genuine semantic reading. Root's inspection of actual read coverage, truncation recovery and literal judgments remains necessary. The imported compute sentinel is a programming guard, not an access-control or security mechanism.

This review establishes neither extraction correctness, exhaustive observability, probability calibration, equivalent token/cost usage, unseen-world nonregression, a twenty-point gain, online acquisition, real validation, novelty nor submission readiness. No optional test expansion is required by the present findings; the remaining gate is root's exact-version freeze followed by the fully manifested actual run when its inputs exist.
