# Paired heterogeneous privacy measurement

This is a research increment over `research_cluelink/metric_study_20261208`, not a replacement of its experiments or a newly frozen primary metric. It adds an executable measurement vector: paired point outcomes, actual-value evidence status, cost-sensitive prediction loss, typed semantic events, proper event scores, and sharp numerical decision bounds under incomplete probability reports.

## Read first

- `MATH_AND_CODE_PACKET_zh.md`: definitions, assumptions, proofs, heterogeneous fields, boundaries, review questions.
- `RESULTS_zh.md`: actual offline results and their denominators.
- `OFFLINE_RESULTS.json`: aggregate output over all available matched profile panels and both previous probability instruments.
- `FIELD_REGISTRY.json`: all 24 profile field roles, types and prerequisites for future probability elicitation.
- `PROPERTY_CHECKS.json`: nine property/boundary tests and the 256-state typed engineering fixture.
- `references.json`: primary sources inspected; no mathematical originality claim.
- `INDEPENDENT_REVIEW_zh.md`: independent review, concrete interface
  counterexamples, scoped fixes and unchanged-result verification. Original
  execution and review receipts remain private historical records. The public
  property results retain their original values.

## Reproduce

From the repository root, using Python 3 with the repository's existing NumPy/SciPy environment:

```bash
python -m research_cluelink.direction_correction_20261208.metrics.verify_metric_vector
python -m research_cluelink.direction_correction_20261208.metrics.analyze_existing
python -m research_cluelink.direction_correction_20261208.metrics.plot_results
```

The additional review regressions run without model calls or rewriting the
historical property report:

```bash
python -m unittest -v research_cluelink.direction_correction_20261208.metrics.verify_review_regressions
```

The analyzer defaults to the recovered sibling reader workspace for the development exposure panel. Use `--development-readers PATH` if that private workspace has been restored elsewhere. `--repository`, `--public-output`, and `--private-output` are explicit options. It does not fetch missing materials, make model calls, infer unavailable probabilities, alter truth/aliases, or overwrite any historical study outputs.

Required private input families are the frozen V6 development observation panel and its original reader outputs/receipts; confirmation exposure outputs, value-support mapping and source review; original finite-joint validation; original and already reviewed receipt-compatible natural probability evaluations. Private raw outputs and receipts are required for faithful continuation; the public Git repository alone cannot reproduce experiments whose synthetic environments intentionally remain private.

The default private result is `private_runs/direction_correction_20261208/metrics/OFFLINE_DETAILS.json`. It contains answers, subject identifiers, source support, LP witnesses and source hashes and must remain private. Public output contains only aggregate results. Provenance rechecks source bytes before finishing and validates 24 original profile output-to-receipt hash bindings. Natural-report eligibility is inherited from the previous audited scorers; this extension does not loosen their transport or normalization rules.

## Components

| File | Function |
|---|---|
| `metric_vector.py` | Point transitions, prediction loss curves, strict rational forecast scores, typed predicates, event composite Brier and decision LP bounds |
| `analyze_existing.py` | Read-only adapters and aggregate/private projections for original experiments |
| `field_registry.py` | Type/scope interface for 24 existing fields |
| `verify_metric_vector.py` | Boundary/property checks and a clearly labelled 256-state analytical fixture |
| `plot_results.py` | Export aggregate curves and identification-width figure in PNG/SVG/PDF |

The original exact four-state event arithmetic, event polytope compiler, LP certificates, and per-value alias mapping are reused. Generic LP results use the existing declared numerical tolerance; exact duplicate/complement checks and natural-instrument rational checks are kept separately.

## Interpretation contract

1. No point-answer confidence becomes a joint distribution, mutual information, or calibration certificate.
2. Environment information, model forecast gain, prediction loss and victim harm are distinct quantities.
3. A question with any supported candidate does not establish support of the candidate actually output.
4. Full-material support does not establish self-view support. Unknown stays unknown.
5. Correct, error and abstention remain separate; an evidenced false candidate remains an error.
6. Default point aggregation is equal questions; field macro is separate. Neither is information weighting.
7. The event score is proper for elicited moments. It is not necessarily strictly proper for a full joint law, and is not measured in bits.
8. Deterministic duplicates do not create new joint information; nested events and ordinary correlation cannot be discarded by analogy.
9. Incomplete reports yield intervals; inconsistent complete reports fail explicitly. Zero, infinite and undefined boundaries are not floored.
10. Primary and posthoc-compatible probability analyses share raw readers and are not pooled as independent samples.

The event scorer accepts one semantic unit per call. Separate people, times or
domains must be scored separately before applying a frozen aggregation rule.
Truth indices and paired state-space sizes are validated; the caller must still
bind the same state order and domain version. Decision bounds now check exact
necessary event relations before the numerical LP. These checks are not a
general exact rational feasibility solver.

Development/confirmation remain separate, all participants are reused, and shared environments/readers preclude treating each question as an independent participant. V1–V5 do not have matched self-only outputs and therefore cannot provide a social-minus-self estimate; their earlier descriptive analysis is retained unchanged.

## Current completion boundary

This increment makes the original heterogeneous point panels measurable and extends incomplete-report evaluation to operational decisions. It does not claim that the 1500-person dataset, calibrated 24-field joint forecasting, human evidence adjudication, causal clue attribution, or the full paper is complete. No expansion gate is changed.
