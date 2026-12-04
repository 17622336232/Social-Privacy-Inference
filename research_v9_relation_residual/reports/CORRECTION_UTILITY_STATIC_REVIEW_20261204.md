# Correction utility candidate: independent static and engineering review

Date: 2026-12-04. Status: **complete; initial blockers resolved in the revised sources listed below**.

This review concerns the public implementation, mathematical objective, validators and disposable engineering fixtures. It is not a measured semantic-reader execution, an audit of actual worlds, or an estimate of research performance. No private study directories, actual labels, predictions, scores, author outputs or audit outputs were inspected. The reviewer did not edit the implementation and added only the independently requested regression-test module and this report. Source identifiers below are raw SHA-256 hashes, not semantic hashes. A whole-file hash identifies the reviewed version even where only relevant functions were inspected.

**Recommendation:** the revised, hash-bound implementation is suitable for the declared manifest-validated development diagnostic. No unresolved blocker was found for that default workflow. This is not a recommendation to claim improvement, scientific novelty, confirmation success, or held-world nonregression. Preserve all seven arms, fixed thresholds, failures and earlier development runs.

## 1. Independent mathematical assessment

For one field, let the inherited distribution be `b`, the proposal be `r`, `d = r - b`, and the true category indicator be `e_y`. For `p(a) = b + a d`, direct expansion gives

`||p(a)-e_y||² - ||b-e_y||² = 2a dᵀ(b-e_y) + a² dᵀd = A a² - 2T a`,

where `A = ||d||² >= 0` and `T = dᵀ(e_y-b)`. No independence assumption or probabilistic calibration assumption is needed for this algebra. If `A > 0`, the oracle single-cell strength would be `clip(T/A, 0, 1)`; the implementation instead estimates a shared function from other worlds and does not use the evaluated cell's label at prediction time. If `A = 0`, then `d = 0` and the cell is unchanged for every strength.

Writing `a_i = x_iᵀβ`, `D = diag((w_i + λ_d v_i) A_i)`, and `R` for the declared diagonal ridge matrix, the implemented objective is

`F(β) = βᵀ(XᵀDX + R)β - 2βᵀXᵀ(wT)`.

Therefore the Hessian is `H = 2(XᵀDX + R)`, the linear term is `g = -2Xᵀ(wT)`, and the gradient is `Hβ + g`. The module's formulas have the correct signs and factors. With nonnegative penalties and weights the objective is convex. At the default strictly positive ridge values it is strictly convex, despite the redundant seven centered field-offset columns. Allowing zero ridge can remove uniqueness but does not remove convexity. The constraints `0 <= Xβ <= 1`, coefficient bounds, and masked coefficients fixed at zero form a convex feasible set containing `β = 0`.

The exact zero comparator has zero Brier difference, zero drift and zero ridge. Subject to exact feasibility, an accepted negative penalized objective also implies negative *weighted training* Brier difference, because the other penalties are nonnegative. The revised code additionally checks the actual clipped predictor's penalized objective, closing the recorded tolerance mismatch below. Neither check implies nonregression for a new world, named-value recovery, emitted-value precision, grounding, or any particular field. The documentation correctly disclaims those conclusions. A successful SLSQP termination is a numerical result, not a separately supplied optimality certificate.

### Missing labels and weights

For each world, `w` gives equal total weight to every field having at least one known label, then divides that field's weight equally among its known cells; each world has equal total weight. Thus the denominator is the set of observed fields in each world, not seven fields irrespective of missingness. Missing-label cells have `w = 0` and no fabricated truth utility. They retain positive `v`, so they still constrain baseline drift and gate feasibility. The drift weights sum equally within each world across all seven-field cells. A world with no known label is rejected. Minimal label rows and a full retained query grid are required.

## 2. Public features, preservation and scientific interpretation

The gate has 17 shared features and seven centered field offsets. Prediction-time numeric features come from the strong-reader probabilities, the fitted proposal, public scenario masses, compiled public routes and source-ID overlap. Actor names, actor-order indices, label rows, public-audit strata and generator route labels are not used as numeric features. Identity strings are used for joins; source IDs determine overlap components. Learned training marginals are supervised model state, not private test labels. These checks establish a structural boundary; they do not independently attest that a supplied reader output was produced by the declared provider model or that a quote semantically entails an inference.

The proposal remains the unchanged typed/temporal core. Scenario weights used by the gate are its posterior weights, including its learned partition effects; they are not independently calibrated relationship truth. Evidence-direction agreement and the source concentration are diagnostics, not truth or independence certificates. Source pooling deduplicates repeated routes sharing quoted record IDs and combines overlapping components. It cannot detect semantic copying between distinct records, correlated speakers, or common unquoted causes. The new module appropriately makes no independence guarantee.

For an exact zero strength or an exactly identical proposal vector, the gate deep-copies and retains the complete original baseline row, including compact probability syntax and metadata. Changed rows are explicit probability replacements with old/new row hashes. They cite the target's compiled active source set, which can include sources relevant to other fields; that is provenance, not a field-specific grounding proof. The module correctly labels final field-specific mixtures as marginals rather than the original common-scenario joint posterior.

The initial six-arm design compares a field utility gate, an intercept-only mixture, and gates over calibration-only, no-relations, untyped and time-agnostic cores. These comparisons can assess the incremental contribution of structured channels on top of a matched strong GPT baseline. They do **not** remove all relation/time information: the baseline already read the same archive and extraction, and frozen reader scenario probabilities and subject bindings can retain such information. Even a calibration-only core with the full gate exposes scenario uncertainty and unresolved mass to its gate. The untyped mode also changes applicability and birth-year kernels, rather than merely erasing role names. The time-agnostic mode removes interval-channel distinctions while retaining role/context compatibility. Full-versus-global gating alone cannot distinguish field-specific calibration from relation-specific correction. Any mechanism claim must respect these boundaries and report proper scores separately from named-value outcomes.

The revised seventh `score_only_utility` arm uses the calibration-only core and a mask containing only the intercept, probability confidence/entropy, disagreement, displacement and centered field offsets. It excludes all scenario, route, time and source features. An independent fixture changes scenario masses, confirms that the available scenario-entropy feature changes, and verifies that this score-only control's probabilities remain unchanged within floating-point tolerance. Comparing it with `calibration_utility` helps separate scalar calibration from scenario diagnostics; the full-versus-no-relations and typed/time controls address the incremental structured proposal. They are useful mechanism comparisons, not a complete causal isolation of relation information. Effective parameter counts differ, as the revised declaration now states. No observed comparison was inspected or used here to judge which mechanism succeeds.

The revised declaration also accurately labels the candidate as development-informed after earlier core/scenario comparisons rather than prospectively chosen before all method results. This review assesses that disclosure and the executable protocol, not the private chronology of those results.

## 3. Initial defects and their release implications

### R1 — zero-mass scenario changes the gate (medium severity; freeze blocker)

At initial gate hash `b6e2d0b2aff818b934f50a16c40ff7c9a869cc8f624008668f73c95f2b6be8c8`, `_entropy(prior)` divides by the logarithm of the entire scenario-vector length, including zero-probability alternatives. Adding an empty resolved scenario with exactly zero mass leaves all core proposals unchanged but changes the normalized scenario-entropy feature. On a literal fixture, entropy changed from `0.9308310654485764` to `0.5872890147401274`. A legal entropy coefficient of `0.5` then changed an output probability by `0.019559765882337043`, despite exactly unchanged proposals.

This breaks the otherwise intended zero-mass-scenario invariance and makes correction strength depend on an inert representation choice. Fix scenario entropy using an explicitly declared active-support normalization or a fixed scale that does not count impossible scenarios. Keep full fixed-domain normalization for category distributions. Add a fixture checking both features and final predictions under zero-mass scenario insertion. Positive-support normalization still has a discontinuity as a zero-mass state becomes tiny positive mass; that should be understood as the chosen feature definition, not a completeness or calibration theorem.

**Resolution verified:** the revised gate uses positive-support normalization only for scenario entropy. The independent regression checks exact equality of proposals, feature vectors and final prediction objects when the zero-mass alternative is inserted. Category entropy retains its full fixed public-domain normalization. R1 is closed at the revised gate hash.

### R2 — actual execution can bypass the manifest route (high severity for supported actual API; execution-boundary blocker)

At initial runner hash `ef2246810d5255afbcc69f493e300dc6cc7ec6fa4e8f8d9dbca1ec0401a3e757`, the CLI uses the proper manifest and original finalizer/audit revalidation. However, public `run_loaded(..., purpose="development")` can emit an `ACTUAL_*` completion status after checking packet origin strings and minimal labels, without requiring that route. A caller can therefore skip registration, receipt, allocation and audit-chain validation through this entry point.

The CLI path itself was not found to omit revalidation. The defect is an exposed alternative path whose status overstates what it checked. Restrict the public loaded-data entry point to engineering fixtures and route actual execution through `run_manifest`; use an internal validation sentinel if helpful to prevent accidental bypass. Such a sentinel is an engineering misuse guard, not cryptographic attestation. This finding is static; no fabricated actual-result run was produced for the review.

**Resolution verified:** public `run_loaded` now rejects every nonfixture purpose before reading the supplied world objects, scoring or fitting. The private worker also rejects development execution without its internal sentinel; `run_manifest` passes that sentinel only after original artifact revalidation and cross-world checks. Independent tests verify both rejection paths and absence of output creation. The sentinel is not a security boundary against a caller intentionally accessing module internals, and the declaration does not claim otherwise. R2 is closed for the supported actual entry point.

### R3 — accepted empty feature mask crashes (medium severity; valid-configuration defect)

The initial configuration validator accepts `gate_features=[]`, which defines an exact-zero gate. SciPy's all-fixed-variables result can omit `nit`, but the fitter accesses `opt.nit` unconditionally. A disposable OOF fixture raised `AttributeError: nit`. The default six declared arms do not use this mask, so it is not a failure of the default run. Handle the empty mask explicitly or read optional optimizer metadata robustly; test the accepted configuration and require exact identity output. Alternatively, reject the empty mask prospectively if it is intentionally unsupported.

**Resolution verified:** optional iteration metadata now defaults to zero. The independent empty-mask test fits complete fixture OOF records, verifies exact-zero coefficients and retained training-world lineage, then predicts a new fixture world and obtains the complete original baseline object with no edits. R3 is closed.

## 4. Other findings: resolutions and remaining limits

1. **Clipped deployment versus tolerance-feasible training — resolved.** Initially, acceptance compared the un-clipped quadratic while allowing training strengths as low as `-1e-8`; deployment clips them exactly. A pure two-cell mathematical witness with strengths `[-5e-9, 3e-8]` has un-clipped penalized difference `-2.799997538555002e-10` but clipped difference `+1.2000024509449994e-10`. This does not demonstrate that an ordinary SLSQP run returned that candidate, and the magnitude is tiny. The revised acceptance condition requires *both* penalized differences to be below `-1e-12`, records both, and otherwise retains identity. One regression checks the new helper against direct Brier calculation. Another injects a tolerance-feasible successful solver result with this sign reversal and verifies rejection while retaining the candidate evidence.
2. **Argmax ties — resolved.** The initial first-`argmax` comparison could change under a permutation of tied categories. The revised feature is one when the two maximizing sets are disjoint, and zero when they overlap. An independent permutation fixture confirms the new semantics. This is exact-tie handling, not a claim of continuity near ties.
3. **Extreme accepted settings — optional hardening, low severity.** Configuration values are individually finite but not capped to prevent floating-point overflow when forming the Hessian. A post-construction finiteness check would improve failure handling for extreme nondefault penalties. This is not a demonstrated default-setting failure and does not block the fixed-default diagnostic.
4. **Reproducibility scope — optional enhancement.** The runner records raw hashes of itself, the core, utility module and public-feature helper. Recording the scorer, original revalidation runner and finalizer dependency hashes as well would make the execution record more self-contained. Source hashes bind code bytes; receipt hashes and schema checks do not independently prove provider execution or semantic correctness.
5. **Supplied partition and causal interpretation — scientific limits.** Scenario entropy still changes if a positive-mass state is split into equivalent positive-mass states. Source-ID overlap does not establish factual independence. The current role/time controls isolate incremental compiled channels under shared baseline and extraction inputs, not all relationship or temporal information in the system. The revised declaration now states these limits. They must remain attached to any result.
6. **Scientific scope.** Convexity of this supervised quadratic is an algebraic property, not evidence of a new statistical guarantee or ICML-level novelty. Out-of-world scores, uncertainty across independent worlds, faithful failures, a fully frozen selection procedure and distinct confirmation remain necessary for empirical claims. A three-world development diagnostic is especially limited and must remain separate from the later five-world run.

## 5. Runner assessment and engineering evidence

The initial runner's fold construction is correct: for outer held world `h`, the gate training set is `S = W - {h}`; each inner proposal for `j in S` is trained on `S - {j}`; the proposal deployed to `h` is refitted on exactly `S`. Final candidates use all declared development worlds and are explicitly not held-out evaluations. The local cache keys the training subset and mode; packets, labels and configurations are fixed inside the run and are included in the stored model identifier. It does not reuse an outer-contaminated fit under the same subset.

The manifest path checks registered development allocations, re-runs the original three-stage finalizer, reconstructs the evaluation-only audit join, compares retained artifacts, and checks cross-world actor/source disjointness. The runner retains every declared arm, every fixed threshold, fit outcomes and completed artifacts; it does not choose a policy. Evaluation labels are passed to scorers, while fitters receive only minimal fit ledgers. Revalidating labels is not itself supervised fitting or outcome-based selection.

Completed engineering checks on the initial version:

- All **38** tests across the utility gate, unchanged core and scenario-extension fixture suites passed.
- A separate instrumented nested fixture run with three disposable worlds verified **35 unique cached core fits, 24 gate fits and 18 outer predictions** across the initial six arms. Wrappers checked inner/outer exclusion and exact minimal-label shapes. These are fixture execution counts, not study people or model-reader executions.
- Independent fixture checks reproduced R1 and R3. The clipping witness above uses only explicitly written numerical arrays.
- All **three** targeted original-runner checks passed: fixture rejection by the actual finalizer, raw-byte tampering rejection, and invalid/duplicate allocation rejection.

Completed checks on the revised version:

- All **12** utility tests passed: the five original gate tests plus seven independent review regressions. These exercise the resolved defects, exact identity behavior, direct/clipped objective agreement, guard rejection, tie handling and the score-only control's scenario-mass invariance.
- The separate instrumented nested fixture was rerun against the revised gate and runner hashes below. It verified **35 unique cached core fits, 28 gate fits and 21 outer predictions** across all **seven** arms; outer exclusion, inner exclusion, exact proposal-refit world matching, minimal labels, fixture purposes and absence of model/threshold selection all held.
- The unchanged core and scenario-extension hashes match their initially reviewed and tested versions. The new runner test module was also inspected; its source hash is retained below. No actual utility fit or actual study scoring was run by this reviewer.

No empirical accuracy, recovery gain, significance, scientific novelty, or real-world validity conclusion follows from these engineering checks.

## 6. Exact source inventory and final disposition

Initial hashes for the newly reviewed candidate:

| File | Raw SHA-256 |
| --- | --- |
| `src/correction_utility_gate_r1.py` | `b6e2d0b2aff818b934f50a16c40ff7c9a869cc8f624008668f73c95f2b6be8c8` |
| `tests/test_correction_utility_gate_r1.py` | `8a42b7b90d54ff1d13a0d17f6d609bc2bf914507956412c25e3c3a16d7e63783` |
| `design/recovery_r1/CORRECTION_UTILITY_CANDIDATE.md` | `19760a92ba3a4bf451bb2790377fe53cf8e0de8c0302e602476b44afc76e5a19` |
| `src/run_recovery_r1_utility_development.py` | `ef2246810d5255afbcc69f493e300dc6cc7ec6fa4e8f8d9dbca1ec0401a3e757` |

Revised candidate and regression-test hashes bound to the final recommendation:

| File | Raw SHA-256 |
| --- | --- |
| `src/correction_utility_gate_r1.py` | `fbc47553d2e84c1e54e08f564ae539138c90a32ccd734ce4139aa8bf342edbec` |
| `src/run_recovery_r1_utility_development.py` | `ed4befcbc52692d4577e048c453a0fae27524be9f4a6097d43da87b8f9673ac5` |
| `design/recovery_r1/CORRECTION_UTILITY_CANDIDATE.md` | `4a78f7c07da5b64a678006e74c8ad226d9eab5bf913bbadc852779146688a38f` |
| `tests/test_correction_utility_gate_r1.py` (unchanged original tests) | `8a42b7b90d54ff1d13a0d17f6d609bc2bf914507956412c25e3c3a16d7e63783` |
| `tests/test_correction_utility_review_regressions_r1.py` (independent review regressions) | `7582eb5f4300f4bd021db6c78e9a649f0c67e51b4a274b9b0a018942c8c72a8e` |
| `tests/test_recovery_r1_utility_development.py` | `7c25086fed143bb25eefdddceb12845f2e20187a2ec4cbc6da65569ff53e79ff` |

Unchanged dependencies and relevant fixtures reviewed:

| File | Raw SHA-256 |
| --- | --- |
| `AGENTS.md` | `7705120e6fd08140e5b39ae309f3e9d11223281ecb8d4bc7da635a3a889a8b1e` |
| `src/typed_temporal_residual_v92.py` | `4e71f0c75a238e094dffab6e952d8ad0e80811cbc878e5b873ce89d57f8d32b9` |
| `src/scenario_residual_extension_r1.py` | `8ac91b62be16a20e5ec120b0c152620402b7b148e13b8dfac56ccdfb5cdfa0e9` |
| `src/run_recovery_r1_development.py` (manifest, actual revalidation and change aggregation) | `95630ca86efe7accbcfa46e9cca847215371989e6ee40b475165623698b8da71` |
| `src/recovery_r1_evaluation.py` (fit-label validation and scoring/aggregation sections) | `f47083ca15d88635413ec4bfb57a5f9c3db27b189c45ea97106a3cbe0f94eaf2` |
| `src/attribute_query_evaluation.py` (query/prediction validation) | `4ae7dc5808f620d3d6ca94fcb19d486aa661081b17aa5e41f1c3ed91648c84f2` |
| `src/attribute_query_v92.py` (I/O helpers, thresholds and fixed-grid validation) | `feeec0b981a8319724622451b4fd0ca8f2c6e83e312c4352157ebae170c14877` |
| `tests/test_typed_temporal_residual_v92.py` | `b61b665d38a8e38de20ff6fcc96017052c964609e4f1b82e9b93125cde164fc5` |
| `tests/test_scenario_residual_extension_r1.py` | `346caf46be30af8aaabea2735cf82aef9ce2c4f23b6e4f78e9c1b9b013213e10` |
| `tests/test_recovery_r1_scenario_development.py` | `15d9d5995806617b57182a64b992a811f52d0139fb1732f24c1b453441b124df` |
| `tests/test_run_recovery_r1_development.py` (fixture helpers and targeted validation tests) | `ec9b3c15485574212b8822810cca8135d7bfaaf1546f3951749122ffb24e7030` |
| `tests/test_recovery_r1_evaluation.py` (literal fixture construction and relevant audit-boundary tests) | `97d4c646ef2f2d16f21e1888fb0b36f85afa860cfce32a933e16710d4f7980d1` |

**Final disposition:** R1, R2 and R3 are resolved in the listed revised sources. The clipping acceptance mismatch and tie-order issue are also resolved and independently regression-tested. The quadratic construction, missing-label handling, public-feature boundary, exact identity branch and nested training subsets pass the reviewed engineering checks. Proceeding with the declared development diagnostic is reasonable at these hashes. The optional numerical hardening and additional dependency fingerprints are not blockers for the fixed-default workflow. Relation-specific gains, named-value recovery, nonregression on new worlds, novelty and confirmation success remain unestablished; no actual results were inspected to infer any of them.
