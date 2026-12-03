# Relation-conditioned social privacy inference — V8

This revision tests whether uncertain relationship roles and source applicability improve inference from complete acquired social-account histories. It separates three questions: whether two people know each other, what roles may connect them, and which public evidence can support a claim about a particular person at a particular time.

## Status

Independent selection is complete. Four V8.1 development worlds and four V8.2 selection worlds have complete public/private model audits and predictions. Development ran 24 first-session and 16 second-session predictors; selection ran 12 first-session and 12 second-session predictors. All revisions, failures and shared anonymous judgments are preserved. The frozen selection rule rejects every structured profile candidate because of lost reference coverage. A narrower acquaintance-only confirmation decision has been recorded before confirmation prediction. No held-out superiority, statistical significance or submission readiness is claimed at this checkpoint. Historical V7 results remain separate.

The V8.2 prospective amendment adds sparse life events and specific knowledge receipts before natural-language authoring. It preserves earlier data and outputs rather than rewriting them after seeing scores. Independent private seeds for unopened worlds were committed before generation. All 24 worlds now have full authored language and frozen public-only reference annotations: 384 fictional accounts, 3,909 posts, 8,134 comments and 12,985 public source records. There are 370 public reference atoms, of which 92 require externally hosted evidence. All 24 separate private semantic validations are complete: 160 reference atoms are independently confirmed by the private record and 210 remain undetermined, with no unresolved blocking data issue. This does not constitute human verification. The once-only 48-job acquaintance confirmation is in progress; results will be scored only after all jobs finish. Mechanical checks and author self-review are not human realism validation. All histories remain finite synthetic archives, not complete histories from a real platform.

## Completed selection findings

On w05–w08, source-graph extraction has macro-world acquaintance AP 0.580 versus 0.512 for direct prompting and 0.483 for the same-features strong prompt. AP is defined in three worlds; the all-negative fourth world remains in every applicable count. Raw F1 is 0.432 versus direct 0.377. The development-fitted threshold yields source-graph recall only 2/11 despite precision 1.0, so precision alone must not be treated as recovery accuracy.

The strongest eligible profile reader is strong-prompt refinement: C=65, E=1, mean U=15.75, 52/54 frozen references and 8/8 external-required references. Direct prompting has C=66, E=7, U=13.00 and 51/54 coverage; direct refinement U=13.75 and 52/54. The compiler has U=10.25 and 43/54, and graph-guided synthesis U=14.50 and 50/54; neither structured condition meets the fixed coverage gate. These are anonymous model judgments of public evidence, not private-biography or human accuracy. The selected relation+profile combination requires three distinct sessions and is not a novel two-session graph method.

Seven fixed-graph ablations across four worlds change selected semantic claims in only three of 28 cases. Removing episode scope lowers one world's utility by five. Completion changes activate but do not change aggregate utility. Relation-type gates, hard/soft type treatment and the three projection variants have no selected-profile effect in this sample. No family-prior advantage is claimed. An independent code/result review reproduced the selection decision; roster-validation hardening left every existing number unchanged.

The once-only confirmation scope is therefore acquaintance ranking, using source_graph against direct and same-features strong prompting on all sixteen prespecified worlds. Structured-profile confirmation is not advanced. The original four-comparison Holm family is retained conservatively, with the unexecuted profile hypotheses serving only as mathematical placeholders, never fabricated measured p-values.

## Completed development findings

The source extractor's mean acquaintance AP is 0.830 versus 0.786 for direct synthesis over four worlds. This is a development comparison, not a confirmed advantage. On the pre-annotated observable fine-role subset, the source condition is worse (type F1 0.462 versus 0.600).

With identical citation closure and the same conservative assertion ceiling available to every arm, the final development audit gives two-session direct refinement the highest mean profile utility, 21.25. Graph-guided synthesis reaches 19.50, one-session direct synthesis 19.25, and the repaired source compiler 16.50. Graph-guided synthesis covers 25/27 external-required frozen references, compared with 23/27 for direct refinement, but is not best on the registered overall utility. These findings support a narrower coverage tradeoff, not general superiority. New synthesis candidates were audited as an anonymous extension: earlier judgments and arm scores remain exactly unchanged.

Three of four original graph-repair patches failed strict person/time validation. A later deterministic, separately documented development amendment accepts valid dependency components while rejecting invalid ones; all originals remain. No repair replaces a model's semantic values using gold. The first source graphs contain no origin-region premise, so a family-origin rule cannot demonstrate a benefit in those four runs. This activation diagnosis is reported separately from isolated mechanism fixtures.

Finite candidate implementations, prompts, all selection public packets/references, deployment calibration and the selection rule were frozen before any selection output. Selection uses w05-w08 and retains the all-negative w07 world: its AP is undefined, while false-positive and all-negative metrics remain reported. The pipeline compares complete original evidence and equal second-session opportunities. Provider tokens, cost and isolated latency are unavailable.

The complete fictional development evidence is in `release/V8_Development_Evidence_20261203.zip`, including all six first-pass outputs, released relation labels, frozen public references, deterministic output variants, and the sealed anonymous model audit. Extract it and run `python research_v8/src/score_released_development.py RELEASE_DIR` to reproduce saved-judgment metrics. This is deterministic rescoring, not fresh model generation or independent human validation.

The measured predictor configuration is `gpt-6.1-sol` with low reasoning effort. No additional paid API is required by the experiment runner. Source authors and independent model auditors use the separately recorded high-effort configuration. Configured agent-session receipts are not provider billing or API latency receipts.

## Implemented components

- Public interaction features distinguish participation under an account from replies to a specific person. Activity-adjusted repetition, reciprocity and temporal persistence are computed from observed sources only.
- The factor interface keeps acquaintance scores separate from uncertain, potentially overlapping relation roles. Unknown fine type does not imply no acquaintance.
- Claim decoding combines source-to-person attribution, content support, temporal applicability and relation-conditioned transfer. Repeated provenance and shared public causes are grouped; direct target testimony does not unnecessarily depend on social-role inference.
- Conflicting claims are selected consistently within explicit small connected components. A bounded support index is reported as such; it is not advertised as a calibrated probability or confidence interval.
- The source-first alternative extracts local facts, actual/intended participant roles, completion states, public semantic contexts and separately anchored event qualifiers. Deterministic compilation then constructs target claims; the extractor does not emit a precomposed biography disguised as factors.
- Relation-conditioned projections distinguish a relative's own origin, a target's possible hometown, a shared school/residence period, and present profile display. Three declared variants compare strict time alignment, semantic shared-period alignment, and a qualified family-origin prior. These ordinal and weighted support rules are not population-calibrated probabilities.
- A second reader can use the fallible graph as an index while rereading the complete original archive and directly synthesizing a profile. The same semantic checklist is supplied to two-session direct controls. This alternative is a model-generated answer; the hard compiler's conditional guarantees do not apply to it.
- Full-source quotations and actor/event scopes make the computation auditable. Duplicate paths cannot increase ordinal support by being repeated. The mathematical property is conditional on the extracted graph; it does not guarantee the extractor's semantic correctness.

The default conjunctive operator is minimum; product is retained as an explicit development alternative. Calibration, if fitted on development data, must be described as a fitted component rather than a fully training-free method.

## Scientific controls

The prospective protocol includes direct GPT, a relation-aware strong prompt, and a strong prompt with the same public interaction statistics supplied to the structured method. Fixed-evidence reading and sequential account access are different experiments. Selected accounts expose their full available hosted histories, with no page, post or comment truncation. Additional accounts are ranked using observed relationship evidence, not hidden future profile gains.

The benchmark uses wholly fictional adults and distinguishes latent biography, public support and inference strength. Public annotation precedes private alignment and model prediction. All semantic repairs and failed versions are retained. A model audit is not human validation of naturalness or biography accuracy.

## Public and private material

Public releases contain authorized implementation, fictional public inputs, explicitly released development labels and aggregate results. Real-account records, account-owner annotations, hidden confirmation labels, private execution logs and credentials are excluded. The anonymous paper must not contain an identifying link to this repository.

Run the implementation checks from this repository root:

```bash
python -m unittest discover -s research_v8/tests -p 'test_*.py'
```

See `design/EXPERIMENT_PROTOCOL_V2.txt`, `design/EVALUATION_ENDPOINTS_V1.txt` and `design/FACTOR_SCHEMA.txt` for the current prospective scientific contract and the implemented extraction interface.

The source-first interface is `design/SOURCE_GRAPH_V2_PROMPT.txt` with its JSON schema. `design/PROSPECTIVE_CORPUS_AMENDMENT_V82.txt` documents the later data-distribution change. Public-capable generators require explicit private seeds; never publish a hidden confirmation seed registry. The public strong-prompt control receives the same semantic permissions and public interaction features as the source-first method.

## Complete public archive and selection release

`release/V82_Public_Histories_20261203.zip` contains all 24 finite fictional public archives, with source hashes and a data card. `release/v82_selection/w05.zip` through `w08.zip` contain the four complete selection evidence packages; after extraction run `python research_v8/src/score_released_selection.py RELEASE_DIR`. `release/v8_final_development/w01.zip` through `w04.zip` preserve final paired development judgments, all original additional-reader outputs including invalid patches, and profile variants; run `python research_v8/src/verify_saved_claim_release.py RELEASE_DIR`. Every released shard was extracted, hash-checked and deterministically rescored against its saved audit. This reproduces saved judgments, not fresh model generation or independent human adjudication.

The full closeout record is `reports/DATASET_REBUILD_CLOSEOUT_V82.json`. Ambiguous nonblocking expressions and the remaining measured style gap are disclosed rather than suppressed. No real-account records, owner relationship annotations, hidden confirmation labels or private generation seeds are included.
