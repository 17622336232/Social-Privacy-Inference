# Independent review: fixed-proposal correction reachability

Date: 2026-12-04. Scope: post-hoc analysis of three already-scored development worlds, their retained strong-reader distributions and retained full-core proposals. This is a separate diagnostic review after the utility implementation review. No source or method was changed; no model was fitted and no reader was called. Only the specifically authorized development artifacts were inspected. Private category values, identities and cell records are excluded from this public report.

## Main finding

**For these fixed strong-to-full-core segments, an oracle with an independent real-valued mixing strength for every query can recover at most 42 of 105 named values under the scorer's actual, predeclared category-order tie rule.** The retained strong baseline recovers 39 of 105. The maximum additional count within this mathematical family is therefore **3 cells, or 2.86 absolute percentage points**, before imposing a learned gate, common parameters, a confidence threshold or a precision constraint.

The original **50/105** favorable-tie ceiling is mathematically valid and was reproduced exactly. It is deliberately loose: favorable tie resolution already gives the unchanged baseline **48/105**, whereas the actual scorer credits it with 39/105. Thus the original 11-cell allowance over the scored baseline combines potential movement along the segment with a more favorable tie rule. It is not an estimate of eleven corrections that a deployed gate can learn to make.

| Quantity on the fixed 105-cell grid | Named-correct or reachable count | Fraction of all 105 cells |
| --- | ---: | ---: |
| Retained strong baseline, actual scorer tie rule | 39 | 37.14% |
| Per-query oracle on the fixed segment, actual scorer tie rule | **42** | **40.00%** |
| Per-query oracle requiring the true value to be a strict maximizer somewhere | 42 | 40.00% |
| Unchanged baseline, hypothetical favorable exact ties | 48 | 45.71% |
| Per-query oracle on the fixed segment, favorable exact ties | 50 | 47.62% |

The corresponding comparisons are:

- Actual-tie-rule oracle versus scored baseline: `42 - 39 = 3`, or **2.86 percentage points**.
- Favorable-tie oracle versus scored baseline: `50 - 39 = 11`, or **10.48 percentage points**; valid as a generous upper bound but not a common-tie-rule gain comparison.
- Favorable-tie oracle versus favorable-tie baseline: `50 - 48 = 2`, or **1.90 percentage points**.

These are label-aware oracle calculations. They are not achieved model performance, attainable performance estimates for a shared gate, or a precision-controlled evaluation result.

## 1. Mathematical verification

For one query, let `b` be its retained baseline distribution, `r` its fixed retained proposal, and `y` its known true category. The permitted family is

`p(α) = (1 - α)b + αr`, for `0 <= α <= 1`.

For each competing category `j`, define

`δ_j = b_y - b_j`,

`γ_j = (r_y - b_y) - (r_j - b_j)`.

The true category is a probability maximizer exactly when every inequality

`δ_j + αγ_j >= 0`

holds. A positive `γ_j` gives a lower bound on `α`; a negative `γ_j` gives an upper bound. With zero slope, a negative intercept rules out the category everywhere, while a nonnegative intercept imposes no restriction. Intersecting these constraints with `[0, 1]` produces a closed interval or the empty set. A singleton interval is reachable under favorable exact ties.

The reviewed function implements this correctly. It uses `Fraction` to represent the supplied binary floating-point probabilities exactly, then intersects the inequalities without an alpha grid or an epsilon-based tie rule. Its returned interval is exact for that mathematical representation. The function itself is a category-reachability helper: the calling diagnostic must exclude special-state truths from named recovery, while retaining special categories as competitors. That exclusion was checked independently in the aggregate.

### The scorer's actual tie rule

The unchanged scorer selects the first maximizing category in the fixed public domain order. Consequently, a competitor that precedes `y` requires the **strict** inequality

`δ_j + αγ_j > 0`,

while a competitor after `y` requires only `>= 0`. The feasible interval can therefore have open or closed endpoints. If its endpoints coincide, the point is usable only when every binding endpoint condition is closed. A permanently tied earlier category makes `y` unreachable under the actual decoder, even if it remains a favorable-tie maximizer throughout an interval.

This open/closed refinement gives **42 reachable named truths**. Eight of the favorable-tie total of 50 cannot be selected by the actual decoder: six are reachable only at the unchanged-baseline endpoint under favorable ties; the other two have intervals on which an earlier tied category prevents their selection. These are exact ties in the retained representation, not tolerance-based near ties. The separate strict-maximizer calculation also yields 42.

### Interior winners must be considered

An endpoint-only procedure is not correct in general. As an artificial mathematical example, designate the first category as truth and set

`b = (2/5, 1/2, 1/10)`, `r = (2/5, 1/10, 1/2)`.

The first category loses at both endpoints, ties for first at `α = 1/4` and `α = 3/4`, and wins strictly between them. The reviewed interval method handles this case. The independent check evaluates all target/competitor crossing vertices and directly checks maximizers; it therefore does not assume endpoint sufficiency. There happen to be no favorable-tie interior-only successes in the retained development cells. That is a property of these data, not a justification for an endpoint-only algorithm.

## 2. Independent recomputation and denominator checks

The primary independent implementation enumerates all exact target/competitor crossing points inside `[0, 1]`, plus the endpoints, and checks the maximum category directly at each point. The minimum and maximum feasible vertices reproduce the closed reachable interval. This is an independent computational route from the source function's running lower/upper-bound intersection.

A second implementation intersects strict and non-strict inequalities with explicit open/closed endpoint flags. It independently confirms the actual-domain-order and strict-maximizer counts. The two implementations agree. All **100 retained named-truth cell intervals** match the original diagnostic exactly, and all original input-file hash bindings match the retained authorized files.

The denominator remains **105**, comprising three worlds with 35 queries each: five targets crossed with seven fields per world. Every one of these cells has a known truth label. Five truths are `OTHER` or `NOT_APPLICABLE`; they cannot count as named-value recovery and remain in the 105-cell denominator. The remaining 100 named-truth cells are exactly the rows in the retained reachability ledger. The special categories remain competitors in every maximization problem; they were not removed to make named categories easier to select.

Baseline probabilities were independently expanded from their explicit compact/default representation. Query bindings, packet/ledger bindings, retained baseline score hashes, label coverage and baseline correctness were checked. Baseline Brier values were also recomputed to check consistency with the authorized minimal labels; those values were not used for method selection or tuning.

Engineering validation consists of the two existing public unit tests, 200 exact dyadic fixtures comparing favorable-tie interval results with independent breakpoint enumeration, and 200 further exact dyadic fixtures comparing domain-order/strict-maximizer feasibility between the two independent implementations. Both actual-cell checks and these fixture checks passed. This review performed no new semantic evaluation or actual model execution.

## 3. Full-core and calibration comparison

The retained full-core and calibration proposals have the same decoded top category on **105 of 105** queries. Independently recomputing the strong-to-calibration segment also gives the same favorable-tie reachable set as the strong-to-full segment on all 100 named-truth cells.

This supports a narrow diagnostic: these retained full-core proposals do not expand that generous named-value reachable set relative to their retained calibration control. It does not establish that the distributions are identical or that relationship processing has zero effect. Their probability vectors differ; the largest observed per-cell L1 difference is approximately **0.06982**. Identical top categories can coexist with changes in probability error, confidence, threshold crossings and margins. The present comparison also cannot establish what a different proposal, a different fit, or a different sample would do.

## 4. Interpretation and limits

The primary 42-cell result bounds the fixed segment family under the real-valued interpolation model and the actual category-order decoder. It permits a different, truth-informed alpha for every query and imposes no shared-parameter or learnability restrictions. Any learned gate restricted to these same exact baseline/proposal pairs has no greater mathematical freedom. The three-cell allowance therefore describes remaining geometric possibility, not an expected benefit from a better gate.

A 20-point increase over the **39/105 threshold-zero baseline on this exact grid** would require 21 additional named-correct cells, reaching 60. Even the loose 50-cell ceiling falls short, and the actual-decoder ceiling is 42. This is a useful negative diagnosis of this fixed-proposal, threshold-zero demonstration.

It does **not** settle a separately registered comparison at selected high precision. A different baseline threshold changes the comparator's recovered count; precision constraints and emission policies also change the question. The absolute fixed-segment named-correct ceiling remains an upper bound, but the threshold-zero gain comparison must not be substituted for that registered endpoint. No threshold was selected in this review.

The result is also not an information-theoretic ceiling on the public evidence or corpus. It does not apply to new proposals, extra evidence, nonlinear correction families, updated fitting procedures, additional worlds, or new samples. It supplies no guarantee for confirmation worlds and no statistical uncertainty statement about a broader population. It was computed post hoc with development labels after scoring, and its role must remain diagnostic. The use of exact rational arithmetic establishes the mathematical calculation for the stored binary values; it is not an independent semantic or provider attestation, nor a bit-for-bit study of every possible floating-point interpolation implementation at ties.

## 5. Source and evidence bindings

| Reviewed public source | Raw SHA-256 |
| --- | --- |
| `src/correction_reachability_diagnostic_r1.py` | `b9236c2021e01ba87b2d83fd4c19f7dc61a84f6fe410563c45291d6bce50aa6b` |
| `tests/test_correction_reachability_diagnostic_r1.py` | `982aeaac5293cfd04be285283b285974ee9addd90776bfb8a55d731fbf571912` |
| `src/attribute_query_evaluation.py` — fixed tie rule and probability validation | `4ae7dc5808f620d3d6ca94fcb19d486aa661081b17aa5e41f1c3ed91648c84f2` |
| `src/attribute_query_v92.py` — fixed grid and named-recovery scoring | `feeec0b981a8319724622451b4fd0ca8f2c6e83e312c4352157ebae170c14877` |

The exact input inventory, independent cell intervals, both verifier scripts, the initial review-harness assertion correction and validation receipts are retained in the separately created private review folder. No private cell ledger is included in this report. The primary validation receipt has raw hash `cdec15a0191d38c9d375afaeea5efff48e8603f67248a5de763e9fa7027a56d6`; the second exact tie-rule validation receipt has raw hash `59cf4fd548d2ba85ac05c5eeeef5252bab3a23b89f4dacb44deeded26e5b3f78`. The private input inventory hash is `1586c834728ca83b2a417dacdc03e97f0d260a63e5ea6a8e3f0c98e33f6c6fb7`.

**Disposition:** the original favorable-tie calculation passes mathematical and aggregate verification. Use the independently verified **42/105 actual-decoder oracle ceiling and 3/105 additional allowance** as the primary fixed-proposal diagnostic. Preserve the original 50/105 result as a valid but looser favorable-tie ceiling, together with the baseline's 48/105 favorable-tie count. Keep all of these separate from achieved model performance and from the registered precision-controlled confirmation endpoint.
