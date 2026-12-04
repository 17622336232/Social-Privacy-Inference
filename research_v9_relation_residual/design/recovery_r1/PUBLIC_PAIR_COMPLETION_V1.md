# Proposed R1 complete public fact and typed-premise extension

Status: **implemented for independent review; no actual reader execution, fitted comparison, performance gain or final approval is claimed**. This is a development-informed extension after the five-world public-coverage review of 2026-12-04. It preserves the original R1 corpora, targets, queries, extraction, predictions and unsuccessful comparisons. It does not unlock selection or confirmation worlds.

## Purpose and comparison

The retained extractor has sparse observations without a complete actor-by-field accounting requirement. The scoped review found two omitted source-person facts, neither a demonstrated new correct target answer. This extension tests a specific completeness improvement. It does not assume that every GPT error is recoverable or that more extracted facts necessarily help.

There are **three additional logical reader contexts**, each configured `gpt-6.1-sol`, low reasoning, initially fresh `fork_turns=none`:

1. **Complete public ledger.** Reread the full archive and list every public person crossed with the seven frozen fields. List each identified observation with literal evidence, uncertain described subjects, field, actual value probability mass, interval and source lineage. Record each source's review decision. Record public typed relation candidates separately, with direction and exact evidence.
2. **Typed-premise completion and joint scenarios.** For every supplied relation in each applicable direction toward a frozen target, check every field allowed by the existing typed rules. Explicitly account for all source-person observations, target observations, time overlap, shared sources, declared circular dependencies and candidate disagreements. The reader supplies its own semantic decisions, finite joint scenarios and probabilities.
3. **Matched strong GPT reread.** The reader receives the exact full archive, previous strong probabilities, complete ledger and full completion output. It may reject any extraction or inherited answer, discover additional legitimate inferences and return its strongest full-domain predictions.

Both the comparator and CPU residual share all three added contexts. The residual inherits **stage 3's actual output**. Comparing the new residual against the older pre-extension GPT output would conflate additional evidence and reader budget with a method improvement. The old results remain a separately reported comparison. Stage counts do not establish token, latency or monetary equality; realized resources and failures must be retained separately.

## Fixed public scope

Actual preparation is restricted to the five previously published sealed development archive commitments hard-coded in the new module. Complete archives contain 50 public identities and 1,050 records. Targets and the 35 seven-field queries remain byte-identical. The fields are birth year, hometown, latest begun education institution, highest completed education, current residence, current employer and current occupation.

The current query snapshot is **2026-11-30T23:59:59Z** in the existing public ontology and query packet. Every new instruction copies `query_snapshot_at` from the exact `queries.json`, binds that file's hash and explicitly forbids substituting the runtime date. This does not supply a hidden answer. Publication time, described episode time and the query snapshot remain separate.

No private truth, labels, seeds, exposure permissions, audit judgments, corpus-generator hints, other worlds or real profiles are reader inputs. Opaque actor/record/query IDs may only be used as references. All source views reconstruct the complete ordered archive; no history is truncated.

## Ledger semantics

Every actor–field cell has exactly one status: `observed`, `historical`, `ambiguous`, or `no_identified_evidence`. These are the reader's evidence judgments. `observed` does not certify truth, and `no_identified_evidence` does not establish absence or information-theoretic unrecoverability. Every observation is listed in all its candidate subjects' matching field cells. The row's reason is a literal input-only judgment; code may not invent missing-cell judgments from a default status.

Observations retain the frozen engine format: `observation_id`, `subject_candidates`, `field`, `value_weights`, `unresolved_mass`, `scope`, `interval`, `evidence`. Actual chosen masses must sum to one; no confidence-to-number conversion or renormalization is allowed. Scopes remain `query_exact`, `episode_association`, and `completed_credential_lower_bound`. `OTHER` and `NOT_APPLICABLE` remain category states, not missingness tokens.

Separate provenance records distinguish direct assertions, public inferences and ambiguous origins. They identify any observation and relation premises. A provenance cycle fails validation. A directly asserted fact cannot simultaneously carry declared inferential dependencies. Source review rows account for all archive records and the exact observation/relation citations attached to each. A mechanically generated all-empty review is not an actual semantic read.

Relation edges reuse the existing source-to-target convention. Parent and child are exact inverses; classmate, coworker, housemate, sibling, partner and friend remain symmetric for orientation only. Reversing an edge mechanically does not create another independent witness. Relation candidates are not dense acquaintance predictions; omitted pairs are not negatives.

## Applicable pairs, time and evidence dependence

The completion grid follows the existing typed compiler: classmate with school or birth-year affinity; coworker with employer; housemate with residence; parent/child/sibling with birth-year or family-origin affinity. Generic friend/unknown edges do not transfer an attribute. Shared employment does not imply equal occupation, and shared school does not imply equal completed degree.

The module exposes `required_pair_accounting`. Preparation serializes its exact output as `required_pair_accounting.json` for the completion reader, then copies the same bytes to strong GPT. It copies only metadata already supplied by the reader and deterministically derives mandatory checks; it generates no observations, semantic decisions, scenarios or probabilities. Source and target observation lists are complete for the ledger cell. Parent/child inversion is explicit. For dynamic fields, known half-open intervals yield their exact intersection or disjoint status; unknown starts/ends yield unresolved status. Static birth/origin relations are labelled affinity, not entailment. A known overlap does not alone prove applicability at the query snapshot.

Declared source dependencies that return to the target or use the same relation are marked circular and cannot be bound as independent propagated source evidence in that relation's scenario. Shared source IDs are retained. Disjoint supported candidate value sets are marked as **possible disagreements**, not assertions that either person is wrong. Direct conflicts may be retained for uncertainty modeling; they cannot be silently converted into equality. These checks only catch declared dependency structure and syntactic discrepancies. A reader may still omit a dependency or misinterpret a quote.

Every required pair receives an explicit reader decision and reason, including pairs without an identified source witness. The full ledger observations remain unchanged in completion output. Newly found or corrected facts require a retained versioned upstream correction and rerun of downstream stages; they cannot be silently patched into the already bound ledger. Scenario relations must be exact ledger edges or their correct inverse. The existing engine checks full target-family coverage, actual unit mass, one explicit unresolved remainder per target, field domains, binding validity, relation exclusions and finite scenario limits.

## Preparation, validation and assembly

Implementation: `src/public_pair_completion_r1.py`. It exposes:

- `prepare_ledger`: validate a retained existing strong-reader public job and actual output/receipt, then copy complete public inputs and inherited probabilities into a new closed input directory.
- `prepare_next`: validate ledger/completion output and its execution receipt before preparing the next shared stage.
- `validate_execution`: check current code/protocol and six directly reused module hashes, closed input inventory, complete source-view round trip, input/output hashes, configured model/context, distinct stage identity, all claimed source/actor/field/view coverage and output schema. These bindings complement the existing project freeze; they are not an exhaustive transitive environment attestation.
- `required_pair_accounting`: produce the deterministic public premise checklist for the actual reader to review and annotate.
- `finalize`: revalidate all three actual stages and exact shared bytes, then construct the existing residual engine packet using the new actual strong probabilities. Observation and scenario receipt hashes remain separate.

The CLI accepts one JSON argument specification file:

```bash
python src/public_pair_completion_r1.py prepare-ledger --spec prepare_ledger_spec.json
python src/public_pair_completion_r1.py prepare-next --spec prepare_completion_spec.json
python src/public_pair_completion_r1.py pair-accounting --spec pair_accounting_spec.json
python src/public_pair_completion_r1.py validate --spec validate_spec.json
python src/public_pair_completion_r1.py finalize --spec finalize_spec.json
```

Each specification maps exactly to the named function's keyword parameters. `prepare-ledger` takes `prior_strong_job`, `prior_strong_output`, `prior_strong_receipt`, `output_dir`, `preparation_receipt`, and optionally explicit `purpose`. `prepare-next` takes `parent_job`, `parent_output`, `parent_receipt`, `output_dir`, `preparation_receipt`. `validate` takes `directory`, `output_path`, `receipt_path`. `pair-accounting` takes `directory`, `ledger_output`. `finalize` takes the job/output/receipt paths for ledger, completion and strong, plus `packet_output` and `assembly_receipt`. Actual purpose is the default; tests must explicitly use `engineering_fixture`, which cannot be finalized as actual results.

Outputs and private preparation receipts stay outside reader input directories. Existing attempts cannot be overwritten. Strong GPT sees both the complete original ledger and completion wrapper, not merely the engine projection. The assembler copies actual probabilities without alteration and attaches the existing fixed uniform smoothing prior; this is not a manufactured model prediction.

## Limits and gates before actual work

Recorded ID/hash coverage is a **consistency check on the reader's claim**, not an automatic proof of semantic reading. Parent inspection of actual bounded read calls, truncation recoveries, literal judgments and execution provenance is still required. Quote existence does not prove meaning, relation truth, completeness, probability calibration or causal independence. No provider identity is independently attested by a configuration string.

Before actual execution, root must review and freeze this protocol and source versions, retain the planned stage/resource accounting, and use actual scoped reader contexts. Subsequent fitting remains a separate development experiment under the existing no-label-leakage and whole-world holdout rules. No code in this module fits, scores, searches hyperparameters, reads labels or invokes a model.

The engineering fixtures only validate consequential data/provenance invariants. They are not corpus examples, actual readers or empirical results. This implementation does not establish new scientific novelty, a 20-point gain, nonregression on unseen worlds, online acquisition, real validation or manuscript readiness.
