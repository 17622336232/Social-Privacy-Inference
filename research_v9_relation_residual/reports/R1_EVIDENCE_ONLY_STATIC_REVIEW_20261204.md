# Independent review of the evidence-only residual candidate

Date: 2026-12-04. Reviewer: a separate model-assisted implementation reviewer. Decision: **PASS for the declared development evaluation**, for the exact source versions below. This is a code/mathematics/engineering review, not human validation, measured method performance, scientific novelty certification or a submission release.

## Reviewed versions and scope

| Artifact | Raw SHA-256 |
|---|---|
| Candidate plan | `d38fa68fe81a35061b9b483508f7cefb9635046afef605f808a0c44f16d5e912` |
| `src/evidence_only_residual_r1.py` | `5f0e289a2e2c5138f17626bac3e3222b2590601e0f8de1e23e7bb67e86698b19` |
| `src/run_recovery_r1_evidence_only_development.py` | `3f2ff6e41c0abaeb1139fefa05f6d798dbde6978fe977201038dbc8584f03ebf` |
| Unchanged finite-scenario core | `4e71f0c75a238e094dffab6e952d8ad0e80811cbc878e5b873ce89d57f8d32b9` |

The reviewer read the complete new implementation, runner, plan and tests, and the reused inference/derivative and manifested validation boundary. Only literal engineering fixtures were executed. No actual study prediction, label, audit, private world or future allocation was opened for this review. The reviewer inherited project context; this is not represented as an outcome-blinded scientific review. No production source change was required.

## Mathematical and implementation findings

The implementation removes all14 global calibration and training-marginal channels and estimates no label marginals. Its75 coefficients apply only to the retained public evidence channels. Activity is determined independently of labels and fitted coefficients from a value contrast in at least one positive-prior public scenario.

For active fields, the reduced joint distribution is proportional to the scenario prior times the product of smoothed baseline probabilities and their evidence exponential tilts. Inactive fields have the original baseline factor, independent of the scenario; each such factor integrates to one. Omitting inactive factors from scenario normalization is therefore correct for this explicitly defined candidate. It is not a claim that every inactive, scenario-dependent constant feature from another model can be removed without changing that other model.

The inherited marginal derivative remains correct on the reduced active-factor joint. Inactive known fields contribute their constant Brier losses, remain in the equal-world/equal-known-field denominator, and have zero parameter gradient. Drift weighting also remains over the complete field grid. Missing truth supplies no fabricated label term. The objective is not claimed convex.

The exact unsmoothed identity is a separate model member from the smoothed nonzero family. Optimizer failure, malformed or nonfinite coefficients, bound violations, a zero vector, or a worse penalized training objective prevent deployment of a nonzero candidate. These checks concern training behavior; they do not prove improvement on a held-out world.

Prediction copies inactive rows exactly as JSON objects, retaining sparse representations, numeric zeros, reasons and citations. This is an object/canonical-row identity invariant, not a claim that the containing serialized prediction file preserves the provider's original raw bytes. A nonzero update to an active sibling field does not change an inactive field.

## Evaluation boundary

The actual entry point requires all five original development allocations and default settings, checks the candidate-plan hash, and invokes the unchanged original reader/audit revalidation chain before fitting. Each outer prediction trains on exactly the other four worlds; only minimal training label ledgers reach fitting. Held-world audit judgments and truth remain in evaluation. Public loaded-data entry points accept engineering fixtures only. The internal sentinel prevents ordinary accidental bypass; it is not a cryptographic or adversarial security boundary.

All four arms, the exact inherited comparator, optimizer candidates, activity/patch ledgers, fixed-threshold scores and repaired/broken counts are retained. The runner does not select a method or threshold and cannot open confirmation through this entry point.

## Verification and retained failure

**Nine tests pass:** the six implementation tests and three independent checks. The independent checks compare all seven field marginals and scenario probabilities against explicit enumeration of the complete small joint distribution; verify equal world weighting with different sets of known fields and an inactive known loss; and verify that a successful optimizer status does not admit invalid, out-of-bound, zero or worse candidates. The original derivative check uses finite differences, and the runner fixture checks all four arms with whole-world label isolation.

The first independent enumeration used naive sequential summation and differed by2.35e-14 against a2e-14 tolerance. That failed run and test source are retained. Only the reference summation was changed to `math.fsum`; factor products, production code and tolerance were unchanged. The complete nine-test rerun passed. This was a numerical defect in the review reference accumulation, not a correction to study outputs.

Review tests are in `tests/test_evidence_only_review_r1.py`; original checks are in `tests/test_evidence_only_residual_r1.py` and `tests/test_recovery_r1_evidence_only_development.py`. Exact logs, source snapshots and review receipts are retained in the private implementation record.

## Limits that must remain in reporting

“Active” means a public feature contrasts candidate values. It does not certify that evidence is sufficient, correctly bound, current, independent or useful. An active field can receive the declared0.0001 smoothing even when its effective local learned tilt is zero; activity alone is not proof that a learned relationship caused a particular change. The ablations may change both available evidence channels and which fields are active.

The finite scenario family and source-overlap pooling retain their original semantic and independence limitations. Exact inactive identity does not establish nonregression on active fields. No20-percentage-point improvement, new real validation, information-theoretic recoverability result or ICML-level novelty is established by this review. Actual development outcomes must be measured and retained separately.
