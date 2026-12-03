# Relation-conditioned social privacy inference — V8

This revision tests whether uncertain relationship roles and source applicability improve inference from complete acquired social-account histories. It separates three questions: whether two people know each other, what roles may connect them, and which public evidence can support a claim about a particular person at a particular time.

## Status

Independent selection testing is in progress. Four V8.1 development worlds have complete authored public records and independent public/private model audits. Six single-pass predictor conditions and sixteen additional second-session predictors have been run. These include graph repair, matched direct refinement, and fallible-graph-guided synthesis. All development revisions, failures and shared anonymous judgments are preserved. No held-out superiority, statistical significance or submission readiness is claimed. Historical V7 results remain separate.

The V8.2 prospective amendment adds sparse life events and specific knowledge receipts before natural-language authoring. It preserves the earlier development data and outputs, rather than rewriting them after seeing scores. Independent private seeds for unopened worlds were committed before their generation. The four V8.2 selection worlds have complete language, public annotation and independent private validation, containing 2,360 public sources. Their labels have not been given to predictors. The sixteen confirmation worlds have passed structural and agenda checks; language authoring is a separate ongoing phase. Mechanical checks are not a completed natural-language benchmark or a realism validation.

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
