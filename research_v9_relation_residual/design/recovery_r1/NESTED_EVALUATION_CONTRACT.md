# R1 scenario-extension development evaluation

The implementation is `src/run_recovery_r1_scenario_development.py`. It reuses
the exact actual-reader manifest and full artifact revalidation of
`run_recovery_r1_development.py`. It accepts three to five complete R1 development
worlds. No selection or confirmation allocation is accepted. The candidate
source closure, configurations and reader freeze are retained in
`DEVELOPMENT_METHOD_PLAN.json`; this is a development plan, not confirmation
release or achieved performance.

For each outer held world, every core model and gate excludes that entire world.
For each gate-training world within the remaining worlds, its core model also
excludes that gate-training world. Thus the gate learns from core predictions
that did not use their own world's labels. After fitting the gate, its core is
refitted on all outer-training worlds and used on the outer held world. The
held labels enter the scorer only after prediction. Independently reviewed
public-support strata are evaluation-only, never predictor features or fitting
labels. All original reader probability objects, actual failures and full
optimization candidates remain available.

Six candidates share the same actual GPT stages and minimal training labels:

| Candidate | Core | Explanation gate |
|---|---|---|
| full_gate | Typed and temporal | Six public features plus scalar mixture |
| fixed_q_mixture | Typed and temporal | Fixed original explanation weights; scalar mixture only |
| calibration_gate | Calibration and training marginals | Same gate/mixture capacity |
| no_relations_gate | Direct evidence only | Same gate/mixture capacity |
| untyped_gate | Untyped relation transfer | Same gate/mixture capacity |
| time_agnostic_gate | Typed transfer without time distinctions | Same gate/mixture capacity |

The five original residual arms are separately retained by the original R1
development runner. Strong GPT is identical across these comparisons. Threshold
grids are unchanged; neither runner selects the best model or operating point.
An additional source-feature ablation can be registered separately if a later
method claim depends on that individual feature.

Within a retained run, a core model is reused only for the identical sorted
training-world subset, mode, input packets, labels and configuration. This
removes duplicate CPU fitting without creating new data access. With three
worlds the full nested/final-candidate workflow has 35 distinct core fits across
five modes; this count was exercised in an explicit engineering fixture. With
five worlds the deterministic subset structure permits 80 distinct fits across
five modes. These counts exclude gate optimizer iterations and do not claim
measured runtime on actual archives.

Every outer prediction, score, repair/breakage ledger, gate and core model is
saved. Final candidates refitted using all development worlds are stored
separately; their fitting losses are not held-world evaluation. Optimizer
fallbacks and failed runs remain visible. The output does not certify that
explanation weights are true relationship probabilities, that updates never
regress, or that any named-recovery goal has been achieved.

Actual entry point after the complete actual manifest exists:

```bash
python src/run_recovery_r1_scenario_development.py \
  --manifest private/recovery_r1_evaluation/development_manifest_001.json \
  --output-dir private/recovery_r1_evaluation/nested_development_attempt_001
```

The three dedicated engineering checks cover insufficient-world rejection,
actual/fixture separation before fitting, and a complete three-world nested run
with inspected fit/predict boundaries, identical-subset reuse and all six arms.
They passed. No actual R1 reader output or new measured improvement existed when
this contract and initial development plan were written.
