# Relationship-conditioned residual inference — V9

This is an implementation and dataset-reconstruction checkpoint for the Social-Privacy-Inference project. It does **not** report a completed 1,500-person V9 corpus, a 20-point improvement, or a submission-ready ICML paper. See `reports/CORPUS_LANGUAGE_PROGRESS.json` for actual language and independent-audit counts; a registry entry is not a completed person in the corpus.

## Three research contributions

1. Discover acquaintances and time-scoped relationship types from public cross-account interactions and the actually acquired account frontier.
2. Infer target profiles through relationship-conditioned, baseline-relative edits, accounting for attribution, time, uncertainty, contradictory evidence and damage to correct inherited claims.
3. Build a substantial replayable fictional dataset and retain separately authorized real validation. Event alignment is an internal step of contribution 2.

## What changed

Historical scale and ceiling audits found that an earlier 1,500-person corpus existed, while the later natural-language reconstruction contained 384 people. The V8 selection reference set was nearly saturated by strong GPT reading and contained no reference fact requiring relationship-type-conditioned transfer. The historical relationship-learning diagnostic also finds that most apparent F1 improvements arise from score calibration; it does not establish a reliable large ranking gain.

V9 therefore registers 30 disjoint fictional 50-account worlds, 9,000 post opportunities and 22,500 comment opportunities, with temporal relationships, individual knowledge, exposure and disclosure constraints. Actual original language is authored separately. Targets are selected by a committed randomization only after complete language and independent model audits, without consulting GPT errors or desired gains. The rates are designed assumptions, not estimates of a real platform population.

Before any V9 reader prediction, V9.1 prospectively amended worlds w04–w30 to permit third-person references and genuinely shared school/work-context evidence. The original w01–w03 pilot is preserved. Every amended writer sees all latent truth for consistency, while separate dated per-actor permissions govern what may be disclosed. The final corpus is planned as 150 original-pilot actors plus 1,350 amended-regime actors, counted once. No opportunity quota guarantees public recoverability; no world is regenerated to depress GPT performance. All confirmation worlds use the designed enriched regime, so its prevalence is not claimed to match social platforms.

## Implemented method

`src/relation_frontier.py` computes public interaction and observation features from acquired records only. `src/relation_residual.py` fits a public correction with the actual GPT acquaintance log-odds as an offset; zero correction returns each original score exactly, including 0 and 1. The frontier accepts the measured compact score matrix or its lossless normalization, never inventing scores for missing pairs. Historical diagnostic weights cannot control new V9 acquisitions.

`src/profile_pipeline.py` prepares and ingests actual fresh reader jobs, fits audited CPU edit models and applies the learned policy. `src/residual_learning.py` learns baseline-relative edit utility; `src/residual_ledger.py` selects compatible edit bundles and preserves every unchanged baseline claim exactly. No fitted model means exact baseline fallback. This identity property does not guarantee quality after a learned edit. The historical offset diagnostic explicitly retains a harmful public-feature correction and a strong score-only nonlinear control; see `reports/RELATION_RESIDUAL_DIAGNOSTIC_SUMMARY.json`.

The same actual GPT first pass is shared by strong direct refinement, a RARR-inspired evidence/revision adaptation and our residual proposal. All second-stage arms receive the same complete acquired evidence. Reader stages, input bytes, output bytes and CPU costs remain separate resource quantities; equal stage counts are not claimed to imply equal token costs.

The first original-pilot world now has genuine completed low-effort GPT first-pass, strong-refinement and residual-proposal executions. Independent blinded atomic adjudication finds that both the first pass and strong refinement recover all 16 eligible reference cores. Their grounded precision is 97/98 and 109/111, respectively; publicly supported details without registry confirmation are explicitly separated from confirmed truth. Exhaustively checking the 64 compatible subsets of the six proposed edits finds zero additional core coverage. This is a one-world development ceiling diagnosis, not an achieved method improvement. See `reports/PROFILE_READERS_W01_DEVELOPMENT.json`. A second world has an actual completed first pass but no independently scored output yet.

An initial zero-coverage display failure is retained alongside the exact-input retry. `src/reader_views.py` provides lossless compact columnar views of every source, public feature and inherited claim; it performs no semantic extraction. `src/score_profile_audit.py` binds the blinded judgments to exact output hashes and computes evaluation-only candidate-pool ceilings. No V9 edit learner has yet been fitted; the current unfitted policy returns the exact baseline.

The primary registered goal is +20 **absolute percentage points** of confirmed, publicly supportable reference-fact coverage over strong GPT refinement, with grounded precision checked separately. Actual results are required before claiming that goal. See `design/EXPERIMENT_PROTOCOL_V9.json` and `design/PIPELINE_IMPLEMENTATION.txt`.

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
