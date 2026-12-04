# Executable V9.2 finite joint-scenario residual

## Status and scope

`src/typed_temporal_residual_v92.py` is an implemented, CPU-fitted research candidate. It has **not** been fitted on actual V9.2 development readers and has no V9.2 benchmark result. Hand-constructed fixtures verify software behavior only. The implementation neither establishes algorithmic novelty nor demonstrates the requested 20-percentage-point improvement.

The output is exactly seven fixed fields: birth year, hometown, most recent education institution, highest completed education, current residence, current employer, and current occupation. Relationship-conditioned episodes supply possible evidence about those fields; they do not become extra profile questions. School attendance does not imply graduation. A classmate's old school does not establish the target's latest institution. A former colleague's employer does not establish the target's current employer.

The precise name is **finite reader-supplied joint-scenario residual**. A scenario jointly proposes subject bindings, relationship types, time intervals, and public context applicability for one target. The engine checks schema, quoted-source membership, mass, selected impossible role combinations and identifiers. It does not certify semantic coherence, mutually exclusive interpretation, actual probability calibration, or exhaustive coverage of the possible social graph. Those are reader and independent audit obligations.

## Why this is a fitted method rather than copying a neighbor

The starting distribution is an actual strong GPT answer over the complete, frozen public vocabulary. An evidence reader supplies uncertain public observations and finite joint scenarios. A low-dimensional model learns how much typed and time-specific compatibility should change that answer. Positive, zero and negative fitted coefficients are allowed. Historical association, current applicability, incompatible timing and unresolved context have separate channels. No generic rule copies a colleague's occupation or a classmate's highest degree.

The model learns a shared scenario weighting across all seven fields. For example, a school interpretation compatible with the target's existing school distribution can increase that interpretation's weight, which changes its contribution to birth-year affinity. An alternative subject binding or non-classmate explanation remains in the supplied mixture. This is actual cross-field dependence through one latent scenario, not seven independently added scores described as joint inference.

It is still a limited conditional model. It has no joint inference across different target people, no multi-hop belief propagation, and no guarantee that a scenario absent from the reader output will be recovered. The relationship reader can be the bottleneck.

## Exact implemented distribution

For target \(i\), let \(k\in\{1,\ldots,7\}\), and let \(v\in\mathcal V_k\) range over the **full source-defined public domain**, including declared special partitions. Let \(p^0_{ik}(v)\) be the unchanged actual GPT distribution. Let \(q_i(h)\) be the actual reader's supplied mass on finite scenario \(h\), including exactly one unresolved remainder. The engine never invents these masses from qualitative confidence labels.

For a nonzero update only, the implementation uses a fixed positive public prior \(\pi_k\) and predeclared \(\epsilon=10^{-4}\):

\[
b_{ik}(v)=(1-\epsilon)p^0_{ik}(v)+\epsilon\pi_k(v).
\]

The model includes field-specific baseline-temperature and development-marginal controls within a shared feature vector \(\phi_{ihk}(v)\). Its conditional distribution is

\[
P_\theta(\mathbf y,h\mid x_i)=\frac{q_i(h)\prod_k b_{ik}(y_k)
\exp\{s\,\theta^\top\sum_k\phi_{ihk}(y_k)\}}{Z_i},\qquad 0<s\leq1.
\]

This is a discriminative energy correction, not a claimed calibrated generative model of public posts. Define

\[
A_{ihk}(v)=\log b_{ik}(v)+s\theta^\top\phi_{ihk}(v),\quad
Z_{ihk}=\sum_v\exp A_{ihk}(v).
\]

The implementation computes

\[
w_i(h)=\frac{q_i(h)\prod_kZ_{ihk}}{\sum_{h'}q_i(h')\prod_kZ_{ih'k}},\qquad
p_{ik}(v)=\sum_hw_i(h)\frac{\exp A_{ihk}(v)}{Z_{ihk}}.
\]

`_infer_case` evaluates these expressions with log-sum-exp. Normalization is exact for the supplied finite scenario family up to floating-point arithmetic. It is not exact inference over the unrestricted relation graph. Conditional fields factorize given a scenario, but their marginal distributions are coupled through \(w_i\). No held-out truth is read while calculating these weights.

The analytic derivative implemented in `_marginal_gradient` includes the change in scenario weights. If \(\mu_{ihk}=E[\phi_{ihk}(Y_k)\mid h]\), \(T_{ih}=\sum_k\mu_{ihk}\), and \(\bar T_i=\sum_hw_i(h)T_{ih}\), then

\[
\frac{\partial p_{ik}(v)}{\partial\theta}
=s\sum_hw_i(h)P(Y_k=v\mid h)
\{\phi_{ihk}(v)-\mu_{ihk}+T_{ih}-\bar T_i\}.
\]

The engineering finite-difference check includes nonuniform learned-marginal features and all serialized coefficient dimensions. Complexity is \(O(H\sum_k|\mathcal V_k|d)\) per target; memory uses the corresponding feature arrays. The default cap is 128 scenarios. Exceeding it raises an error; there is no hidden top-K pruning.

## Features, temporal meaning and source dependence

The serialization lists 89 feature columns: seven temperature terms, seven training-marginal terms, 28 direct field/time terms, 19 typed relationship terms, and 28 untyped-control terms. Many are disabled by an ablation or identically zero for a particular packet. This count is the common serialized inventory, not 89 independent useful predictors in every arm.

The typed features are deliberately restricted:

| Evidence and relation | Permitted probabilistic compatibility | Important limit |
|---|---|---|
| Classmate birth year | A fixed broad near-age kernel, fitted coefficient | Classmates need not share a birth year |
| Parent/child birth year | A fixed generation-gap kernel with directed parent/child orientation | This is a soft population assumption, not an identity rule |
| Sibling birth year | A broad age-gap kernel | Siblings need not be the same age |
| Parent/child/sibling hometown | Learned same-value family-origin affinity | Family members can have different hometowns |
| Classmate school | Separate aligned, historical-overlap, disjoint, unresolved channels | School association does not prove latest school or completed degree |
| Coworker employer | The same four distinct time/context channels | Different jobs, organizations and dates remain possible |
| Housemate residence | The same four distinct time/context channels | Residence is not workplace city |
| Direct target evidence | Field/time channels and public subject binding | A historical fact need not equal the snapshot query |
| Completed credential | Compatibility with values at least that completed level | It does not automatically establish the highest level |

Intervals are half-open. An unknown end is not treated as an ongoing interval. A historical or disjoint channel can acquire a useful coefficient from development data; a lack of deductive proof is not automatically zero probabilistic information. Relation context inconsistent with the required school/work/residence context enters the unresolved channel. Birth-year and hometown affinities are treated as biographical and are not given snapshot-current transfer semantics.

A source-derived observation carries a complete distribution over its declared candidate values plus unresolved mass. Unresolved mass weakens the affinity; it is not assigned a hidden answer. A neighbor's special partitions `__OTHER__` and `__NOT_APPLICABLE__` do not produce a transfer affinity. Direct target evidence explicitly assigning one of these partitions can support that same partition; missing disclosure cannot. They remain ordinary output partition probabilities, with evaluation distinctions enforced by the existing evaluator.

For each target, the compiler constructs a source-overlap graph from **active** observation/relation routes in positive-mass scenarios. Sources used by one route are joined. Within each connected component and each `(field, feature channel)`, candidate compatibility is max-pooled. The component is divided by its number of distinct active field/channel pairs, so repeatedly using a shared premise does not provide an unrestricted number of unit contributions. Exact duplicate observations with the same quoted sources have identical outputs. Zero-mass alternatives, unused observations and unrelated batched targets do not change this pooling denominator.

This is conservative feature construction. It does **not** identify every paraphrase, prevent equivalent claims in different public sources from being counted separately, prove independence between source components, or model their correlated errors correctly. Its max pooling can also lose useful detail. Source duplication invariance is a narrow software property, not a theorem about evidence validity.

## Learned controls and training objective

All fitted arms use the same baseline, public ontology, fixed smoothing prior, actual evidence packet, declared development labels, optimizer family and regularization. `calibration_only` excludes direct and neighbor features; `no_relations` keeps direct evidence but excludes neighbor relationships; `untyped` removes role-specific applicability; `time_agnostic` removes the resolved timing distinctions. Strong GPT must receive the exact same actual public evidence/scenario file as the residual method. An evidence-deprived GPT arm cannot support the primary gain claim.

For each field, an additional full-domain marginal \(m_k\) is estimated from **only the separate development-label files**. Each development world's known-label distribution receives equal weight and is shrunk with one unit of the same fixed public prior. The common controls are \(\log b_{ik}(v)\) and \(\log m_k(v)\), each with one fitted coefficient per field. The baseline-temperature coefficient is bounded below by -0.95, keeping its effective exponent positive for the permitted correction strength. These controls are clearly labeled calibration/prior adaptation; their gains are not attributed to relationship inference.

The data-fit term is multiclass Brier loss. Within each world it averages over fields with known labels, then over known cells in that field. Worlds receive equal weight. Missing labels remain missing; they are not assigned a negative, `OTHER`, or `NOT_APPLICABLE` value. All seven cells remain in each ledger.

\[
L(\theta)=\frac1W\sum_w\left[
\frac1{|K_w|}\sum_{k\in K_w}\frac1{n_{wk}}\sum_{i\in I_{wk}}
\|p_{ik}-e_{y_{ik}}\|_2^2
+\lambda_D\frac1{7|T_w|}\sum_{i\in T_w,k}\|p_{ik}-p^0_{ik}\|_2^2\right]
+\frac{\lambda_R}{2}\|\theta\|_2^2.
\]

Here \(K_w\) contains observed fields, \(I_{wk}\) contains known labels, and \(T_w\) contains every target. Defaults are \(\lambda_D=0.05\), \(\lambda_R=0.01\). Brier is the proper predictive data loss; the complete penalized training criterion is not asserted to retain every unpenalized proper-score optimality property. L-BFGS-B fits bounded coefficients with an analytic gradient. The latent mixture makes the objective nonconvex; convergence is not a global-optimum certificate.

The optimized smooth family is compared with the exact unsmoothed identity on the declared penalized training objective. Failure, nonfinite parameters, invalid objective, nonconvergence or a worse fitted objective returns exact identity and records the failed candidate where available. This is a training guard, not held-out method selection or a held-out nonregression guarantee.

## Exact identity, support extension and a counterexample

If the model is identity, correction strength is zero, or every coefficient is exactly zero, `predict` returns a deep copy of the original actual GPT object. It preserves its exact numbers, zeros, ones, reason text, row order, and explicit equal-per-tail representation. The change ledger is empty. No normalization or smoothing is inserted into that branch.

Every nonzero branch uses the declared fixed smoothing rule. It can revive a zero baseline value and makes the final distribution fully supported. Smoothing affects all seven fields, including those without a relational feature; this is recorded explicitly and shared by fitted controls. The exact identity is therefore a separate model member, and the smooth branch need not be continuous at the exact zero point when a baseline contains zeros. This tradeoff is intentional and visible.

**Retaining the GPT baseline cannot guarantee retained accuracy.** Consider a declared two-value thought experiment with actual baseline \((0.6,0.4)\) and the first value as truth. An erroneous learned log-residual \((0,1)\) changes its first-value probability to approximately \(0.356\), so top-1 becomes wrong while both values remain in support. The software includes an analogous three-partition mechanical test. Containing identity in the model family, preserving text, or adding only positive evidence does not prove held-out accuracy, precision, F1 or Brier nonregression.

## Actual reader integration contract

1. Freeze the public archive, complete source-defined ontology, seven-field query grid and the actual model/effort/context policy. No private target menu, latent relation/context ID, generator route, disclosure flag, answer registry or future-world file is a predictor input.
2. An actual public evidence reader reads the complete permitted archive and emits `observations`, `target_hypotheses`, `archive_sha256`, and `scenario_prior_assumption`. The reader proposes public subject bindings, quotes and intervals. Alternative joint interpretations should be mutually exclusive in meaning. It assigns actual numeric masses to each supplied scenario and one explicit unresolved remainder. All mass must sum to one. If the finite family is incomplete, the remainder represents the reader's unresolved/omitted alternatives without invented feature content. A zero remainder is allowed but remains an unverified reader completeness assertion.
3. The reader must stay within the declared finite cap or return a failed/blocked artifact. It may explicitly pool omitted alternatives into its remainder as part of the recorded reading process; the engine never silently drops alternatives, invents that mass, or renormalizes an incomplete list. Product-of-marginals scenario construction must be explicitly declared as an approximation, with its dependence limitations.
4. Run the strong GPT profile control on the complete same public archive **and the exact same evidence/scenario file**. Retain its original full-distribution output, including explicit tail mass. An output lacking any category without an explicit per-category tail probability is rejected. Learned controls receive the same labels as the full method.
5. Retain actual execution receipts, raw output hashes and exact complete source-coverage sets. The assembler validates the public archive projection and its full canonical digest. It checks configured `gpt-6.1-sol`, `low`, fresh `fork_turns=none`, execution ID, complete status, raw output hashes, and an `input_raw_sha256` mapping containing the exact archive, ontology and query-file hashes for both readers. The strong GPT receipt must also bind `input_c1_evidence_raw_sha256`. A receipt is an attestation, not independent proof of provider identity or semantic reading; parent coverage/audit checks remain necessary.
6. Assemble only actual existing outputs with `assemble`. Train C2 on exactly declared development worlds and separate labels. Fixed untrained actual C1 readers are allowed; fitted C1 predictions must exclude their own prediction world and use only declared development worlds. World identifiers are grouping/provenance metadata, never numerical features.
7. Save model, configuration, implementation hash, training-packet hashes, label hashes and C1 lineages. `predict` defaults to held-out mode and rejects a training world. Engineering fixtures require an explicitly named engineering mode and cannot be used as an actual-data fitted model.

`compile_packet` is a strict public-only adapter. `fit` alone receives labels. `predict` has no label argument. The assembly helper generates a fixed uniform public smoothing prior, which is not a fabricated GPT belief. The full public prior must be identical across train/test packets and fitted controls. The existing evaluator's richer private ledgers can be projected into the three training-label keys `query_id`, `truth_status`, and `value`; public observability annotations are not model features.

## Command-line entry points

```bash
python src/typed_temporal_residual_v92.py assemble --queries QUERIES.json --ontology ONTOLOGY.json --baseline ACTUAL_GPT.json --archive PUBLIC_ARCHIVE.json --evidence ACTUAL_C1_EVIDENCE.json --baseline-receipt GPT_RECEIPT.json --evidence-receipt C1_RECEIPT.json --output PUBLIC_PACKET.json --assembly-receipt ASSEMBLY_RECEIPT.json
python src/typed_temporal_residual_v92.py fit --packets DEV_PACKET_A.json DEV_PACKET_B.json --labels DEV_LABELS_A.json DEV_LABELS_B.json --worlds DEV_A DEV_B --config FROZEN_METHOD_CONFIG.json --purpose development --output FITTED_MODEL.json
python src/typed_temporal_residual_v92.py predict --packet HELD_PUBLIC_PACKET.json --model FITTED_MODEL.json --evaluation-mode held_out --output HELD_PREDICTION_AND_LEDGER.json
python -m unittest discover -s tests -p 'test_typed_temporal_residual_v92.py' -v
```

All CLI writes refuse to overwrite existing files. Actual corpus and reader artifacts remain unavailable at this stage. The engineering report identifies disposable fixture runs separately, preserves the initial failed check and corrected cause, and reports no GPT/domain performance.

## Limits on paper claims

The code supports the formulas, fitting, normalization, restricted affinity family, explicit controls, identity branch and failure behavior above. It does not support claims of unrestricted joint graph inference, fully modeled evidence dependence, semantic-proof transfer, actual calibrated scenario probabilities, confirmed real-person profiling, achieved 20-point improvement, or ICML readiness.

The design review already identifies close profiling, residual/revision and graphical-inference prior work. Parent review also identified AutoProfiler, Findings ACL 2026, <https://aclanthology.org/2026.findings-acl.485/>, with official code <https://github.com/yuntaod/AutoProfiler>. A tagging/retrieval/validation agent pipeline is therefore not claimed as a new contribution here. The learned typed temporal residual and its matched-control evidence remain a research hypothesis until actual development experiments and a valid held-out evaluation establish what it adds.
