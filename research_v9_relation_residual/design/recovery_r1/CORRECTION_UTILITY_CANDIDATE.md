# Development candidate: field-wise correction utility

Development candidate dated 2026-12-04. Its implementation and review revisions were completed after the first three-world core/scenario development comparisons and before any actual utility-gate fit. This is explicitly development-informed; it is not a prospective choice made before all method results. It does not revise the frozen corpus, reader inputs, seven-field task, scoring denominator or locked selection/confirmation worlds. No empirical improvement or novel-theorem claim is made.

## Mechanism

The unchanged typed/temporal finite-scenario model proposes a distribution `r` for each field. The inherited distribution `b` is the actual final strong GPT reader, which already sees the same full public archive and shared extraction. For `d=r-b`, define `A=||d||²` and `T=dᵀ(e_y-b)`. The exact multiclass Brier change from accepting a fraction `a` of that proposal is `A a² - 2 T a`.

The new candidate learns **which fields warrant a correction**, rather than applying one global update strength. Its public feature vector includes baseline and proposal confidence/entropy, their disagreement and displacement, scenario uncertainty, public direct/relationship support, unresolved/disjoint time, support for the proposed direction, source-overlap concentration and seven strongly shrunk centered field offsets. No identity-name, actor-order, generator route, public-audit judgment, private relationship or truth feature is accepted at prediction time.

The gate is `a=clip(xᵀβ,0,1)`. On the OOF training proposals it solves the convex empirical quadratic objective

`sum_i [ (w_i + λ_d v_i) A_i (x_iᵀβ)² - 2 w_i T_i (x_iᵀβ) ] + βᵀ R β`,

subject to `0 ≤ Xβ ≤ 1` and declared coefficient bounds. Here `w` balances worlds and known fields, while `v` gives every field the declared drift penalty. Missing labels contribute no fabricated truth term. The zero vector is a feasible exact-GPT comparator. The numerical solution is retained only if the solver succeeds, satisfies the recorded tolerance and improves both this penalized training objective and its recomputed deployed clipped version; otherwise the candidate returns the exact inherited rows.

Defaults: drift0.05, shared ridge0.05, field-offset ridge0.2, coefficient bounds±2, up to600 SLSQP iterations. These are fixed development-candidate settings, not selected using confirmation results. Training feasibility and the zero comparator do not imply nonregression on a new world. Per-field output mixtures are not represented as the original shared-scenario joint posterior.

## Leakage and evaluation controls

Each gate-training proposal must come from a base model fitted on exactly the other declared training worlds. A further outer held world is excluded from **both** base and gate fitting. All true labels are separately bound minimal fit ledgers; audit observability strata remain evaluation-only. The actual entry point reuses the complete frozen reader/audit revalidation chain. The public loaded-data helper accepts engineering fixtures only; an internal sentinel guards accidental bypass of actual manifest validation. It is a programming misuse guard, not cryptographic provider attestation.

Keep all seven declared arms: full utility gate; intercept-only global mixture with the same core; calibration-only core with the full gate; calibration-only core with a score-only gate; no-relations core with the full gate; untyped core with the full gate; time-agnostic core with the full gate. The score-only gate retains only probability confidence/entropy, disagreement, displacement and centered field offsets. It excludes scenario, route, time and source features. This seventh control was added during independent code review before any actual utility-gate run. All arms use the same actual strong-GPT baseline and supervised label availability. Masks differ in effective capacity; equal capacity is not asserted. The previously declared original residual and normalized-scenario extension remain unchanged, separately reported comparators.

These are incremental structured-channel ablations. The inherited GPT predictions and fixed extraction priors may already encode relationship and temporal information; disabling a structured channel does not remove such information from the entire system. The calibration-core/full-gate arm can still use scenario uncertainty and is not the score-only control.

A three-world nested run is an interim development diagnostic. Repeat the same declared procedure when all five development worlds are complete, retaining the earlier run and all failures. Neither a gate's fitting loss nor a favorable interim subset is a confirmation result. No policy threshold or method is chosen by the diagnostic runner; selection remains a later, separately frozen operation under the existing protocol.

## Scope and limits

This candidate addresses the coarse global-update limitation. It cannot create missing public information or restore a true interpretation absent from every supplied proposal. It may improve proper probability error through calibration without improving named-value recovery; the two outcomes must be reported separately. A large recovery gain, ICML-level scientific novelty and external validity still require actual results, mechanism comparisons and separately authorized real validation.

Scenario entropy uses only positive-mass hypotheses, so inserting a zero-mass alternative cannot change it. It still depends on the supplied hypothesis partition and is not invariant to splitting a state into equivalent positive-mass duplicates. Top-category disagreement compares whether the two maximizing sets overlap, avoiding an arbitrary ontology-order choice at exact ties. Source concentration measures overlap of cited source IDs, not factual independence or independent model errors.

Implementation: `src/correction_utility_gate_r1.py`. Engineering fixtures are explicitly artificial and count as zero model executions, zero study people and zero measured research results.
