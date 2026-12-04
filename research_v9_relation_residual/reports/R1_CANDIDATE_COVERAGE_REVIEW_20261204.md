# R1 development review: why relation candidates cover only eight queries

Date: 2026-12-04. Scope: the five already declared development worlds, their original public reader inputs, retained public evidence/scenario outputs, public-only support audits, and the frozen full-mode feature compiler. This review reads no private world truth, fitting labels, evaluation labels, seed bundle, or future-world material. It creates no predictions and changes no corpus, query, reader output, compiler, or method configuration.

## Finding

**The eight relation-active queries are reproduced exactly from the retained public evidence. The immediate bottleneck is that few selected targets have both a field-relevant relation hypothesis and an independently observed applicable source-person fact.** The current compiler is not dropping a large verified pool of such pairs. The scoped source review finds two omitted source facts, but neither supplies a demonstrated new correct target answer: one family-origin fact conflicts with target-specific testimony, and the other sits behind an unverified classmate premise.

The independent public audit identifies exact query support for 18 selected cells. All 18 already have a nonconstant direct feature in the existing evidence packet. All 19 cells labelled historical or narrower support already have some active feature. These are coverage comparisons against a fallible public audit, **not** correctness measurements or an information-theoretic bound.

## 1. Exact public feature accounting

An active query here means that at least one positive-probability supplied scenario produces a nonconstant full-domain direct or typed relation feature for that query. It does not mean that the feature is correct, a fitted coefficient is nonzero, the final answer changes, or the query is recoverable. The trace uses the frozen `_relation_feature`, `_direct_channel`, and `_kernel` functions; it does not load a baseline distribution or fit a model.

| Development world | Queries | Observation records | Scenario states, including remainder | Direct only | Relation only | Both | Neither | Relation-active total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| w01 | 35 | 24 | 16 | 13 | 2 | 0 | 20 | 2 |
| w02 | 35 | 24 | 16 | 9 | 1 | 2 | 23 | 3 |
| w03 | 35 | 24 | 20 | 14 | 2 | 1 | 18 | 3 |
| w04 | 35 | 19 | 20 | 2 | 0 | 0 | 33 | 0 |
| w05 | 35 | 13 | 22 | 0 | 0 | 0 | 35 | 0 |
| **Total** | **175** | **104** | **94** | **38** | **5** | **3** | **129** | **8** |

The retained scenarios contain 102 source-observation/relation joins when repeated appearances in different hypotheses are counted separately. Of those, 87 have no applicable full-mode field-role channel, one supplies only a source special-state value that cannot propagate a named neighbor value, and 14 produce nonconstant relation features. Those 14 instances cover eight distinct target-field queries: three birth-year, two employer, two school-institution, and one current-city query. Repeated hypotheses and repeated facts are not independent witnesses.

The current typed rules require an applicable pair: coworker with employer, housemate with city, classmate with school or birth-year affinity, or family relation with origin or birth-year affinity. They do not transfer occupation merely because people work together; they do not transfer completed educational attainment merely because people studied together; and a generic friend/unknown edge alone does not transfer any of the seven fields. The source's applicable observation must also be bound to that source inside the same scenario. See [`typed_temporal_residual_v92.py`](../src/typed_temporal_residual_v92.py).

The five evidence-reader task and output contracts share the same semantic rules. They cap hypotheses at 128 per target but contain **no 24-observation cap**. The three 24-observation outputs should not be described as the consequence of a verified hard extraction cap. The contract asks for uncertain observations and sparse target scenarios; it does not require an explicit actor-by-field completion ledger. Its sparse outputs are also explicitly not complete acquaintance labels.

## 2. Public-audit support and where the scarcity occurs

| Development world | Exact selected-cell support | Historical/narrower | Association only | Unresolved | No identified support | Relational-inference cells among all 350 actor-field cells |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| w01 | 5 | 6 | 5 | 0 | 19 | 1 |
| w02 | 3 | 6 | 0 | 2 | 24 | 0 |
| w03 | 9 | 6 | 0 | 0 | 20 | 4 |
| w04 | 1 | 1 | 0 | 0 | 33 | 0 |
| w05 | 0 | 0 | 0 | 0 | 35 | 0 |
| **Total** | **18** | **19** | **5** | **2** | **131** | **5** |

Only one of the five all-actor cells labelled supported relational inference is on the frozen 175-query grid. It is labelled historical/narrower and is already relation-active. None of the 18 selected exact-support cells is labelled relational inference. The one all-actor relational cell labelled exact lies outside the frozen target grid. These observations are descriptive: they do not authorize changing targets, replacing worlds, or constructing a favorable evaluation subset.

In w04 and w05 every edge in the retained target scenarios is friend or unknown. This alone explains their zero full-mode relation coverage. The separate public audits identify very little field evidence for the selected targets: two supported cells in w04, and none in w05. Among all actors they identify 21 direct-assertion cells in w04 and nine direct plus nine weak-association cells in w05. Thus the low target activity is accompanied by sparse audited disclosures across these worlds, not merely by one missing scenario binding. A fresh full archive review could still find omissions; this diagnosis does not prove that no such evidence exists.

## 3. What source inspection actually found

The review checked complete linked threads for the examples below. Exact source IDs, literal quotes, full thread contents, and input hashes remain in the private source-bound review ledger. The public report gives case types without target identities or attribute values.

| Public case | Observed issue | Legitimate next action |
| --- | --- | --- |
| w03: explicit parent relation plus omitted parent hometown statement | A real source observation was omitted. The child's separately stated hometown differs. Family-origin affinity is not equality and supplies no demonstrated correction here. | Extract the missing source fact, retain the conflict, and prevent an affinity rule from automatically displacing target-specific testimony. |
| w03: omitted source birth-year testimony under a possible-classmate scenario | The source birth fact is explicit. The complete threads establish that both people attended the same institution at unspecified times, not that they were classmates in an overlapping episode. | Extract the fact; retain the role uncertainty. Do not invent a classmate premise to activate age transfer. |
| w01: source coworker's apparent employer | The auditor's source-employer association originates from the selected target's own workplace statement plus the same coworker link. Returning it to that target would recycle the original evidence. | Preserve source lineage and exclude circular reinforcement. |
| w01: source's former residence | The public statement concerns a former place of residence, not a stated hometown. | Preserve the historical residence fact; do not relabel it as origin. |
| w02: former coworker with no identified employer; shared-life partner with no identified source city | The inspected relationship threads contain no applicable employer/city fact, and the source-person audit identifies none. | A new completion pass may check the complete source timelines; the existing witnesses do not justify manufacturing a value. |
| w04/w05: generic comments about another person's school, and a cohabitation word applied to papers | Complete thread context gives no classmate or human-housemate assertion. | Keep speaker/host/subject separation and literal predicate arguments. Broader keyword propagation would add unsupported structure. |

The eight existing active queries also contain substantial uncertainty. Birth-year kernels encode broad age affinity rather than exact year entailment. Past coworker and school associations lack confirmed snapshot applicability. In the sole current-city relation query, an existing reader scenario marks a joint-residence interval ongoing, so a feature instance compiles as aligned; the public audit calls the target inference historical/narrower. The inspected records assert joint residence at an earlier date and the source's city later, without explicitly confirming continued joint residence at the query snapshot. **A compiler's aligned label follows the supplied interval; it is not an independent semantic certification of persistence.**

## 4. Recommended extension: `r1_public_pair_completion_v1`

This is a proposed next extraction protocol, not an implemented or measured result. A narrowly versioned completion stage is justified by the two verified omitted source facts and the absence of explicit coverage accounting. It should be evaluated as an evidence-generation change, separately from residual fitting.

1. **Keep the existing corpora, target draw, 35-query grids, and domains frozen.** Record this five-world review as development analysis. Do not select examples by whether GPT failed or whether a corrected model wins.
2. **Separate public fact extraction from target scenario construction.** A new reader should read the full archive and produce a 50-person by seven-field ledger with explicit observed, ambiguous, historical, and no-identified-evidence states. “No identified evidence” remains a reader observation, not a truth label. Preserve every fact's described subject, exact quote, applicability interval, and source lineage. Serialize in manageable complete chunks rather than silently truncating the ledger.
3. **Complete applicable source fields for actual relation candidates.** For each retained typed relation, explicitly check its source's applicable field or record that no public witness was identified. Keep symmetric role directions and parent/child direction correct. Check that the two people, relation episode, source fact, and target query are linked by the quoted statements. Shared institution names and ordinary reply activity must not silently become shared cohort or household facts.
4. **Build scenarios from those independently recorded premises.** Preserve unresolved bindings, alternative relations and time continuations, contradictory direct evidence, and one explicit unresolved remainder. A source fact inferred only from the same target must not re-enter as independent evidence. Keep descriptive source facts distinct from statistical affinities and query-level entailment.
5. **Give the strong GPT comparator the same added stages and evidence.** Compare a strong GPT update supplied with the identical complete ledger, relation evidence, raw archive access, and additional reader budget against the residual update. Freeze prompts, models, stage order, budgets, and provenance before new runs; report this extension separately from the retained original baseline. These diagnostic audit annotations and case-specific suggestions must not be supplied as hidden answer hints to a new measured reader.
6. **Audit new coverage before claiming success.** First ask whether the new ledger exposes additional independent, field-relevant public witnesses for the frozen targets, and whether the same-stage GPT already uses them. If coverage remains sparse, changing the residual optimizer alone does not supply missing facts. Preserve null and negative development results and evaluate any performance claim with the separately registered comparison.

There is currently no source-based justification for predicting a 20-point gain from this extension. The review identifies a concrete extraction completeness improvement and several reasons that naive expansion could add error. It does not establish novelty, confirmation performance, or submission readiness.

## 5. Scope, verification, and evidence bindings

All five original evidence payloads were semantically reviewed in lossless compact views: 104 observation records and 94 supplied scenario states. The source-level review read **25 complete threads containing 139 records**: w01 8/35, w02 5/25, w03 9/70, w04 1/2, and w05 2/7, respectively. It did **not** semantically reread all 5,250 archive records. Mechanical loading and audit aggregation are distinguished from semantic source reading. Every quoted evidence substring in the retained packets was mechanically checked against its cited public record, and complete-thread parent closure was checked for the inspected threads. Quote existence does not establish a premise's interpretation or truth.

| Retained review artifact | Raw SHA-256 |
| --- | --- |
| Frozen compiler `src/typed_temporal_residual_v92.py` | `4e71f0c75a238e094dffab6e952d8ad0e80811cbc878e5b873ce89d57f8d32b9` |
| Private public-input coverage trace and full authorized input inventory | `9eaceeaf22e52ed5663b01c5faf00057bc85a763b32ac362879ea11cbf35995a` |
| Private scoped-reading receipt and inspected full public threads | `64965e46db005cc31c5764f686361b76775db4e51e6b27fa92a421ffe02553c6` |
| Private source-bound semantic witness review | `0d1981631739a4df7060fc541724222db7eccc1c1c65f671be7c3dd904df5f10` |

All five public input sets and retained evidence outputs were verified against the existing development manifest's raw hashes; w03 uses its explicitly retained corrected evidence output. The rule projection of all five evidence-reader instruction files is identical, with SHA-256 `932b4c922defb54e95e9e0e235918a968a84d07e618d2a6fb669089872d79389`. No baseline prediction, private answer, or fitted model was needed for this trace.

**Disposition:** prioritize an auditable public fact/typed-premise completion stage, with a stage-matched strong GPT comparator. Preserve the existing eight-query finding and the limited scoped-reading claim. Do not recast sparse evidence or speculative relation routes as a demonstrated opportunity for a large performance gain.
