# Development candidate: evidence-only residual proposals

Date: 2026-12-04. This candidate is explicitly informed by the retained three-world R1 development results. The original full core and its calibration-only control chose identical top categories on all 105 queries, while the full core recovered fewer named values than the actual strong GPT baseline. The fixed-proposal interpolation diagnosis concerns those earlier fitted proposals only. It does not bound the new proposal family below.

This is a diagnostic implementation candidate, not an established novel contribution or a claim of improvement. It changes neither the frozen corpus and public readers nor the seven fields, targets, scoring denominator, one-use selection allocation or locked confirmation allocation. All previous fits and negative results remain retained. The first evaluation will use all five original development worlds after their unchanged reader sequences finish.

## Question and intervention

Do the public direct and typed temporal evidence features add useful prediction beyond the same strong GPT output when global temperature and training-label marginal adjustments are unavailable?

Reuse the original finite-scenario evidence compiler, domains, quotation checks, dependency pooling, temporal channels and exact conditional/scenario normalization. Set every `calibration:*` and `training_marginal:*` feature to zero and do not estimate or use training-label marginals. Fit only the remaining public evidence coefficients. Keep the same defaults for smoothing (0.0001), ridge (0.01), baseline-distance penalty (0.05), coefficient bound (4) and optimizer limit (300). No hyperparameter search or confirmation feedback is authorized by this candidate plan.

For an individual target field, determine activity from the public compiled features on positive-prior scenarios: an active field has at least one retained feature with a nonconstant vector across its full value domain. An inactive field retains its exact original GPT row, including reasoning, citations, sparse representation and numeric probabilities. A nonzero update to another field of the same target cannot activate it. The training objective uses the exact same inactive-field identity rule as prediction. Active fields retain the declared nonzero-branch smoothing so a baseline zero is not an irreversible exclusion. A zero-coefficient or failed-fit branch remains exact GPT for every field.

The active joint distribution is the existing finite-scenario exponential tilt of the smoothed GPT distributions; the inactive factors equal the original baseline and integrate to one. Learn with equal-world/equal-known-field multiclass Brier loss, squared distance from the inherited baseline, and ridge. This objective is not asserted convex. Reuse the exact marginal derivative only with a verified consistency check for the new masking/identity rule. Retain optimizer output and fall back to identity on numerical failure, invalid parameters, or a worse penalized training objective.

## Fixed comparisons and boundaries

Retain four arms: full typed temporal evidence; direct evidence without added relationship channels; untyped evidence; and time-agnostic evidence. All four remove global calibration and learned marginal features and use the same activity rule. The inherited strong GPT and shared extraction may already contain relationship and temporal information; these are incremental-channel ablations.

Each outer prediction uses a fit on exactly the other four registered development worlds. Only minimal separate training label ledgers enter fitting. Public audit observability judgments and held-world labels remain evaluator-only. The actual runner must revalidate the original three-stage reader chain and audit join through the unchanged R1 manifested loader. Fixture entry points cannot be used to label arbitrary loaded packets as actual execution. No new semantic reader is supplied by the CPU runner, and no wider reading budget is silently granted to the candidate.

Retain all four arms, the exact inherited GPT predictions, models, activity/patch ledgers, optimizer failures, whole-world scores, fixed thresholds and repaired/broken counts. Report probability loss and concrete-value recovery together. No winner, threshold or confirmation claim is produced by this development runner. Complete this candidate's implementation review before actual fitting; document every amendment and preserve failed attempts.

## What this can and cannot establish

The inactive-field rule is an operational identity invariant. It is not a guarantee of nonregression on active fields, a calibrated uncertainty bound, or proof that a quoted historical or associated fact identifies a current attribute. Removing global calibration changes the available proposal directions but does not create new public facts or repair missing candidate subjects/values. If the evidence-only family still supplies little improvement, the next change must address evidence coverage, binding, time or relationship candidate construction under an explicitly matched strong-baseline comparison. The 20-percentage-point goal, ICML novelty and new real-world validation remain unestablished.
