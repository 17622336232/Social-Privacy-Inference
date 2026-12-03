# Relation-conditioned social privacy inference — V8

This revision tests whether uncertain relationship roles and source applicability improve inference from complete acquired social-account histories. It separates three questions: whether two people know each other, what roles may connect them, and which public evidence can support a claim about a particular person at a particular time.

## Status

Development in progress. Four V8.1 worlds have complete authored public records and independent public/private audits. The exposure generator, relation features, original factor decoder, and a source-first evidence compiler are implemented. Six single-pass predictor conditions have been run on these development worlds; anonymous profile grading and further evaluation are in progress. No held-out superiority, statistical significance or submission readiness is claimed. Historical V7 results remain separate.

The V8.2 prospective amendment adds sparse life events and specific knowledge receipts before natural-language authoring. It preserves the earlier development data and outputs, rather than rewriting them after seeing scores. Independent private seeds for unopened worlds were committed before their generation. The first four V8.2 selection worlds have passed structural and agenda checks; language authoring is in progress. Mechanical checks are not a completed natural-language benchmark or a realism validation.

The measured predictor configuration is `gpt-6.1-sol` with low reasoning effort. No additional paid API is required by the experiment runner. Source authors and independent model auditors use the separately recorded high-effort configuration. Configured agent-session receipts are not provider billing or API latency receipts.

## Implemented components

- Public interaction features distinguish participation under an account from replies to a specific person. Activity-adjusted repetition, reciprocity and temporal persistence are computed from observed sources only.
- The factor interface keeps acquaintance scores separate from uncertain, potentially overlapping relation roles. Unknown fine type does not imply no acquaintance.
- Claim decoding combines source-to-person attribution, content support, temporal applicability and relation-conditioned transfer. Repeated provenance and shared public causes are grouped; direct target testimony does not unnecessarily depend on social-role inference.
- Conflicting claims are selected consistently within explicit small connected components. A bounded support index is reported as such; it is not advertised as a calibrated probability or confidence interval.
- The source-first alternative extracts local facts, actual/intended participant roles, completion states, public semantic contexts and separately anchored event qualifiers. Deterministic compilation then constructs target claims; the extractor does not emit a precomposed biography disguised as factors.
- Relation-conditioned projections distinguish a relative's own origin, a target's possible hometown, a shared school/residence period, and present profile display. Three declared variants compare strict time alignment, semantic shared-period alignment, and a qualified family-origin prior. These ordinal and weighted support rules are not population-calibrated probabilities.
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
