# Relationship-conditioned residual inference — V9

This is an implementation and dataset-reconstruction checkpoint for the Social-Privacy-Inference project. It does **not** report a completed 1,500-person V9 corpus, a 20-point improvement, or a submission-ready ICML paper. See `reports/CORPUS_LANGUAGE_PROGRESS.json` for actual language and independent-audit counts; a registry entry is not a completed person in the corpus.

The current recorded checkpoint contains **550 actually authored actors and 200 independently sealed actors**. Source-code and development audits exposed deterministic degree, city, birth-year/cohort and public-identifier shortcuts. New authoring for the 19 unwritten worlds is paused while an isolated V9.2 generator is implemented. The accepted plan preserves 550 legacy actors and adds 950 newly designed actors, with separate cohort reporting and a new prospective study. It does not backdate the original study's confirmation. See `design/V92_CORPUS_DESIGN_REVIEW.md` and `reports/METHOD_DEVELOPMENT_STATUS_03.json`.

## Three research contributions

1. Discover acquaintances and time-scoped relationship types from public cross-account interactions and the actually acquired account frontier.
2. Infer target profiles through relationship-conditioned, baseline-relative edits, accounting for attribution, time, uncertainty, contradictory evidence and damage to correct inherited claims.
3. Build a substantial replayable fictional dataset and retain separately authorized real validation. Event alignment is an internal step of contribution 2.

## What changed

Historical scale and ceiling audits found that an earlier 1,500-person corpus existed, while the later natural-language reconstruction contained 384 people. The V8 selection reference set was nearly saturated by strong GPT reading and contained no reference fact requiring relationship-type-conditioned transfer. The historical relationship-learning diagnostic also finds that most apparent F1 improvements arise from score calibration; it does not establish a reliable large ranking gain.

V9 therefore registers 30 disjoint fictional 50-account worlds, 9,000 post opportunities and 22,500 comment opportunities, with temporal relationships, individual knowledge, exposure and disclosure constraints. Actual original language is authored separately. Targets are selected by a committed randomization only after complete language and independent model audits, without consulting GPT errors or desired gains. The rates are designed assumptions, not estimates of a real platform population.

Before their language authoring, V9.1 prospectively amended worlds w04–w30 to permit third-person references and genuinely shared school/work-context evidence. The original w01–w03 pilot is preserved. Every amended writer sees all latent truth for consistency, while separate dated per-actor permissions govern what may be disclosed. The old plan was 150 original-pilot actors plus 1,350 amended-regime actors. Only w04–w11 now have V9.1 language; unwritten w12–w30 are subject to the explicitly separate V9.2 redesign. The old structures and original experiment definition remain retained. No opportunity quota guarantees public recoverability, and no world is regenerated using a GPT score. Designed exposure rates are not claimed to match social platforms.

## Implemented method

`src/relation_frontier.py` computes public interaction and observation features from acquired records only. `src/relation_residual.py` fits a public correction with the actual GPT acquaintance log-odds as an offset; zero correction returns each original score exactly, including 0 and 1. The frontier accepts the measured compact score matrix or its lossless normalization, never inventing scores for missing pairs. Historical diagnostic weights cannot control new V9 acquisitions.

`src/profile_pipeline.py` prepares and ingests actual fresh reader jobs, fits audited CPU edit models and applies the learned policy. `src/residual_learning.py` learns baseline-relative edit utility; `src/residual_ledger.py` selects compatible edit bundles and preserves every unchanged baseline claim exactly. No fitted model means exact baseline fallback. This identity property does not guarantee quality after a learned edit. The historical offset diagnostic explicitly retains a harmful public-feature correction and a strong score-only nonlinear control; see `reports/RELATION_RESIDUAL_DIAGNOSTIC_SUMMARY.json`.

The same actual GPT first pass is shared by strong direct refinement, a RARR-inspired evidence/revision adaptation and our residual proposal. All second-stage arms receive the same complete acquired evidence. Reader stages, input bytes, output bytes and CPU costs remain separate resource quantities; equal stage counts are not claimed to imply equal token costs.

The first original-pilot world now has genuine completed low-effort GPT first-pass, strong-refinement and residual-proposal executions. Independent blinded atomic adjudication finds that both the first pass and strong refinement recover all 16 eligible reference cores. Their grounded precision is 97/98 and 109/111, respectively; publicly supported details without registry confirmation are explicitly separated from confirmed truth. Exhaustively checking the 64 compatible subsets of the six proposed edits finds zero additional core coverage. This is a one-world development ceiling diagnosis, not an achieved method improvement. See `reports/PROFILE_READERS_W01_DEVELOPMENT.json`.

The enriched-regime w04 experiment shares an actual public-atom extraction between structured GPT and the compiled residual arm. The extractor produced 399 atoms and 441 bindings from all 1,050 records; `src/evidence_join.py` compiles explicit subject/context/time proof candidates. The first blinded audit scores initial GPT 22/31, strong structured GPT 25/31, and the best of all 16,384 compatible residual-edit subsets 24/31. A separate second blinded audit of the same immutable outputs scores 24/31, 26/31 and 26/31, respectively. Both versions are preserved; no trained method gain or adjudication consensus is claimed. The entire selected reference set contains no core marked as requiring typed relationship transfer. See `reports/PROFILE_READERS_W04_DEVELOPMENT.json`, `reports/PROFILE_READERS_W04_SECOND_AUDIT_SENSITIVITY.json`, and `reports/METHOD_DEVELOPMENT_STATUS_02.json`.

The next comparison inherits the exact 68-claim strong GPT output in both branches and gives each one additional actual fresh reader. A new blind audit finds 28/31 cores in the inherited baseline, 30/31 in ordinary GPT continuation, and at most29/31 among all64 compatible subsets of the six residual edits. The same inherited output had25/31 and26/31 under the earlier independent audits; differing contextual-core judgments are retained, not rebranded as new predictions. All six edits lack a typed relationship link. The candidate-pool upper bound is not an achieved learned-method result. See `reports/PROFILE_READERS_W04_STRONG_INHERITED_STAGE4.json`.

An additional nonlinear historical diagnostic initializes gradient boosting with the actual GPT probability and includes exact zero correction. Nested world selection compares it with threshold-selected GPT, using the same training labels. Public-feature residual boosting does not beat that control's F1 for either direct GPT or graph-prompt GPT. This unsuccessful engineering variant remains in `reports/NONLINEAR_RELATION_RESIDUAL_DIAGNOSTIC.json`; it is not fresh V9 confirmation.

The compiled arm's unsuccessful reader attempts, a same-context continuation and a mechanical-format repair remain in its cost record. `src/reader_dictionary_views.py` removes repeated serialization with exact round-trip recovery; it does not remove source text or fabricate missing atoms. Configured stage equality does not imply equal realized cost.

An initial zero-coverage display failure is retained alongside the exact-input retry. `src/reader_views.py` provides lossless compact columnar views of every source, public feature and inherited claim; it performs no semantic extraction. `src/score_profile_audit.py` binds the blinded judgments to exact output hashes and computes evaluation-only candidate-pool ceilings. No V9 edit learner has yet been fitted; the current unfitted policy returns the exact baseline.

The primary registered goal is +20 **absolute percentage points** of confirmed, publicly supportable reference-fact coverage over strong GPT refinement, with grounded precision checked separately. Actual results are required before claiming that goal. See `design/EXPERIMENT_PROTOCOL_V9.json` and `design/PIPELINE_IMPLEMENTATION.txt`.

`src/attribute_query_evaluation.py` and `src/prepare_attribute_query_job.py` implement a separately declared secondary probability task. All original targets receive all seven fixed biographical queries from one common public vocabulary; missing labels, publicly unobserved evidence, posterior uncertainty and a true outside-vocabulary value remain distinct. Proper scores and exact named-value recovery are separate from the original core endpoint. This scaffolding is not a trained new method or a reported performance improvement. Its initial development protocol blocks selection/confirmation execution until the final comparison is frozen.

The actual w04 probability reader matches29/35 named values (Brier.221, natural-log loss.529), without a candidate-method comparison. All six wrong top choices have confidence below.5. Degree and current city are constant across the five selected targets; source review confirms broader generator shortcuts. Correct forced-choice values therefore cannot all be described as independently grounded privacy discoveries. `reports/PROBABILITY_READER_W04_BASELINE_DEVELOPMENT.json` preserves the measured result; `reports/PROBABILITY_QUERY_CONCENTRATION_W04.json` reports the separate post-hoc diagnosis. Nothing was removed from the denominator.

## Running the implementation

The code uses Python, NumPy, SciPy and scikit-learn for CPU diagnostics/learning. No paid model API is invoked by these scripts. Actual reader and auditor executions are separate, configured model jobs with retained inputs, outputs, coverage and hashes.

```bash
python -m unittest discover -s tests -v
python -m unittest discover -s src -p 'test_residual_ledger.py' -v
python -m unittest discover -s src -p 'corpus*_tests.py' -v
```

`profile_pipeline.py --help` describes `prepare`, `ingest`, `fit` and `apply`. `corpus_build.py` creates structural opportunities; it never fabricates natural language or model predictions. `corpus_materialize.py`, `corpus_audit.py` and `corpus_targets.py` enforce the authoring, independent audit and target-selection order. `relation_evaluation_labels.py` is evaluation-only and must not be imported by prediction or acquisition policies.

## Scientific and release boundaries

Relationship-conditioned attribute propagation and evidence-based output revision have substantial prior work. The project must show actual gains from learned relationship-specific edit decisions against strong matched controls; module count or terminology does not establish novelty. Six calibration worlds are insufficient for the narrow distribution-free nonregression claim considered here. The optional rigorous selector can return the original baseline; an empirically selected improving policy must be labeled uncertified.

The current repository checkpoint includes safe source, prospective protocols, aggregate diagnostics and independently sealed fictional public archives. Hidden biographies, seeds, confirmation labels, private execution logs, and the existing real-owner roster/text remain private. A synthetic model-audited corpus and a small owner-authorized case study are not equivalent to broad real-world validation. The official ICML template is retained without treating formatting compliance as evidence of submission readiness.
