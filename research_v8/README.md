# Relation-conditioned social privacy inference — V8

This revision tests whether uncertain relationship roles and source applicability improve inference from complete acquired social-account histories. It separates three questions: whether two people know each other, what roles may connect them, and which public evidence can support a claim about a particular person at a particular time.

## Status

Development in progress. The relation-feature extractor, factor interface, deterministic decoder and mechanism checks are implemented. This source checkpoint contains no claimed predictive improvement, statistical significance or submission-ready result. Historical V7 results remain separate; they are not relabelled as results of this implementation.

The measured predictor configuration is `gpt-6.1-sol` with low reasoning effort. No additional paid API is required by the experiment runner. Source authors and independent model auditors use the separately recorded high-effort configuration. Configured agent-session receipts are not provider billing or API latency receipts.

## Implemented components

- Public interaction features distinguish participation under an account from replies to a specific person. Activity-adjusted repetition, reciprocity and temporal persistence are computed from observed sources only.
- The factor interface keeps acquaintance scores separate from uncertain, potentially overlapping relation roles. Unknown fine type does not imply no acquaintance.
- Claim decoding combines source-to-person attribution, content support, temporal applicability and relation-conditioned transfer. Repeated provenance and shared public causes are grouped; direct target testimony does not unnecessarily depend on social-role inference.
- Conflicting claims are selected consistently within explicit small connected components. A bounded support index is reported as such; it is not advertised as a calibrated probability or confidence interval.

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
