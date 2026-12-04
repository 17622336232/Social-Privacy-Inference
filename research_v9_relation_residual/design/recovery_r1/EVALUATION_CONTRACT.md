# Recovery R1: independent public review and whole-world development evaluation

## Provenance and current evidence

These are **new recovery implementations**, written after the prior V9/V9.2 private workspace was lost. They do not reproduce or assert the byte identity of the missing historical public-review join or development runner. The preserved `prepare_v92_reader_sequence.py`, `attribute_query_v92.py`, and `typed_temporal_residual_v92.py` are reused unchanged.

Engineering fixtures contain literal test text, probabilities and receipts. They count as **zero authored study actors, zero model executions and zero measured performance results**. Passing these tests does not establish any improvement over GPT, a non-regression guarantee, or submission readiness. The actual CLI deliberately rejects fixture reader/audit artifacts.

The current utility implements the five existing residual/control arms. A later residual extension must have a separate declared implementation and evaluation entry point; it must not silently replace an arm here.

## 1. Full public audit, before any target selection

`src/recovery_r1_public_audit.py` is independent of fitting code so that the corpus freeze does not freeze future model development. It exposes:

```python
public_audit_contract() -> dict
validate_public_audit_cells(audit_input, audit_output) -> dict
```

The new corpus runner merges `public_audit_contract()` into the public audit input **before the independent audit runs**, then recomputes `audit_input_sha256`. An old partial audit is not converted to this contract by filling missing rows. The checker accepts the actual independent output; it creates no judgments or probability values.

Required archive coverage is all **50 distinct public actors, 1,050 records, and 350 distinct actor–field cells**. The fields, in fixed order, are:

1. `birth_year`
2. `hometown`
3. `education_institution`
4. `attained_education`
5. `current_city`
6. `employer`
7. `occupation`

`annotations` has required `attribute_cells` and optional `relation_annotations`. Each attribute cell has these exact required fields:

| Field | Mechanical contract |
|---|---|
| `actor_id`, `field` | One existing public identity crossed with one of the seven fields; each pair appears once. |
| `candidate_values` | An explicit list of distinct nonempty literal strings, possibly empty. Literal out-of-vocabulary evidence is retained; it is not automatically turned into a truth category. |
| `evidence_strength` | One of the five declared enums below. No numeric confidence is inferred. |
| `query_entailment` | One of the five independent public-entailment strata below. |
| `record_ids` | Distinct exact IDs present in the same public archive. |
| `relation_premise_record_ids` | Distinct exact public IDs. A `supported_relational_inference` cell needs both this list and `record_ids` to be nonempty. |
| `time_scope` | The auditor's explicit nonempty string about scope or unresolved time. |
| `identity_resolution_status` | `resolved`, `ambiguous`, `unresolved`, or `not_applicable`. |
| `reason` | The independent auditor's nonempty explanation. |

The optional `source_categories` list uses the four original source-category strings. No other cell fields are accepted. `evidence_strength` is exactly one of `direct_public_assertion`, `supported_relational_inference`, `weak_association`, `no_identified_public_evidence`, and `unresolved`.

The independent five-way strata remain separate:

| Independent `query_entailment` | Original scorer compatibility value |
|---|---|
| `exact_query_value_supported` | `supported` |
| `historical_or_narrower_fact_only` | `qualified` |
| `distributional_association_only` | `qualified` |
| `no_identified_public_evidence` | `unobserved` |
| `unresolved` | `qualified` |

The compatibility mapping does not erase the five-way ledger. In particular, unresolved is never silently treated as no evidence. An absent audit means **observability unavailable**, not that every field is unobserved.

Optional sparse relation annotations have exactly `source_actor_id`, `target_actor_id`, `role`, `time_scope`, `record_ids`, and `reason`. The two identities must be distinct and public, citations must exist, and the role uses the existing role vocabulary. Missing relation annotations are **not negative acquaintance labels**. This is not a completed dense C1 endpoint.

The checker also verifies the audit input hash, exact full reviewed-source coverage, issue ID/severity structure and declared contract. A semantic audit can fail while its 350-cell structure is mechanically valid. The separate original generic audit finalizer controls whether the audit passed. No structural check certifies that a reader actually understood a source, that the semantic judgment is correct, or that public evidence is exhaustively identified.

## 2. Truth-preserving evaluation join

`src/recovery_r1_evaluation.py` exposes:

```python
join_public_review(artifacts, input_raw_sha256, purpose="actual")
# -> (new_evaluation_labels, unchanged_minimal_fit_labels, join_receipt)

join_files(paths, output_dir)
# Actual-only file wrapper; creates a new private attempt directory.
```

The `paths` mapping must contain all 15 `JOIN_INPUT_KEYS`:

| Role | Retained artifact |
|---|---|
| `archive` | Complete public archive, using the same bytes as the initial reader job. |
| `ontology` | Complete unchanged public ontology, using the same reader-job bytes. |
| `queries` | All five post-seal targets × seven fields, using the same reader-job bytes. |
| `construction_receipt` | The exact initial reader's public-only query construction receipt. |
| `registration` | `design/recovery_r1/STUDY_REGISTRATION.json`. |
| `language_seal` | Versioned R1 language seal. |
| `target_selection` | Post-seal selected IDs and their R1 study/allocation/version bindings. |
| `author_receipt` | Retained original `author.execution.json`. |
| `consistency_receipt` | Exact generic `latent_consistency.receipt.json`. |
| `public_audit_input` | Full independent public input, including the new contract. |
| `public_audit_output` | Actual original full 350-cell output. |
| `public_audit_execution` | Retained high-effort fresh-context execution receipt. |
| `public_audit_receipt` | Exact output of the original `finalize_audit_receipt`. |
| `source_evaluation_labels` | Original private truth ledger with `public_status=unreviewed`. |
| `source_fit_labels` | Original minimal fit ledger from the same private-label construction. |

The actual join:

1. Rechecks all 350 independent public cells and the complete public archive.
2. Re-runs the unchanged `corpus_audit.finalize_audit_receipt` on the retained public input, output and execution. The supplied core receipt must equal its output exactly. Extra receipt decoration is not silently ignored.
3. Re-creates `make_language_seal` from the exact author, consistency and public receipts, then adds exactly the published R1 seal fields. The declared R1 schema replacement and study/allocation/language-version/freeze/registration/audit-contract commitments are checked. Arbitrary extra seal fields are rejected.
4. Re-runs the unchanged `make_queries` from the seal, selection, ontology and registration raw-byte hash. Both resulting queries and construction receipt must be exactly equal to the retained artifacts.
5. Checks that the original evaluation and minimal fit ledgers have identical truth for all 35 queries.
6. Copies the evaluation ledger, attaches the independently authored cell selected by **public identity and field**, and applies the documented compatibility mapping. The source truth is never replaced by an audit candidate, even if they disagree.

The output `fit_labels.json` has only `query_packet_sha256` and `labels`. Every row has only `query_id`, `truth_status`, and `value`. Extra public-audit fields on this boundary cause rejection; they are not silently stripped by the fitter. Missing truth remains `truth_status=missing_label, value=null`.

The separate `evaluation_labels.json` contains the exact copied public cell and a `public_review` provenance block binding every input raw hash, the core audit receipt, seal and source labels. `join_receipt.json` binds both outputs canonically. The corpus selector separately validates the underlying full latent-consistency and author artifacts before target selection; this evaluation join retains and checks their exact seal-bound receipts, rather than claiming to redo the authoring or private semantic audit.

Run the actual join from the project directory:

```bash
python src/recovery_r1_evaluation.py \
  --input-paths private/recovery_r1_evaluation/r1_w01/join_paths.json \
  --output-dir private/recovery_r1_evaluation/r1_w01/join_attempt_001
```

`join_paths.json` maps each role above to a retained file path. Relative paths are resolved relative to that mapping file. Every attempt directory must be new. An invalid audit or chain produces `FAILED.json`; original inputs and invalid attempts remain unchanged.

## 3. Manifest for actual development only

`src/run_recovery_r1_development.py` accepts **2–5 distinct development allocations**, each from `r1_w01` through `r1_w05`. It refuses old `w12` allocations, one-use selection worlds, confirmation worlds, repeated allocations, repeated world IDs, and duplicate public actor/source identities across admitted worlds.

The manifest top level is exactly:

```json
{
  "schema_version": "recovery-r1-actual-development-manifest-1",
  "study_id": "relation_residual_recovery_r1",
  "registration": {"path": "<retained registration path>", "raw_sha256": "<actual SHA-256>"},
  "worlds": ["<2–5 complete world entries, as described below>"]
}
```

This is a schema illustration, not an executable manifest or a record of actual completed worlds. A world entry has exactly `allocation`, `world_id`, `reader_jobs`, `reader_job_raw_sha256`, and `artifacts`.

`reader_jobs` maps `initial`, `evidence`, and `strong` to their three distinct complete retained input directories. `reader_job_raw_sha256` maps each of those three names to an exact filename → raw SHA-256 inventory, including instructions, lossless views, common files, manifests and permitted prior outputs. The original finalizer checks that these directories contain only authorized inputs.

`artifacts` maps **all 26 roles** to `{ "path": ..., "raw_sha256": ... }`: the 15 join roles above plus:

| Additional role | Meaning |
|---|---|
| `initial_prediction`, `initial_receipt` | Actual first-stage raw distribution and execution. |
| `evidence_output`, `evidence_receipt` | Actual shared public observations/joint-scenarios output and execution. |
| `strong_output`, `strong_receipt` | Actual final matched strong-GPT refinement and execution. |
| `packet`, `assembly_receipt` | Exact three-stage finalizer outputs. |
| `fit_labels`, `evaluation_labels`, `join_receipt` | Three outputs of the new actual join. |

Use the helper to compute hashes from existing files rather than hand-transcribing them:

```python
import sys
sys.path.insert(0, "src")
from run_recovery_r1_development import prepare_manifest

# world_path_specs is an explicit list of 2–5 mappings. Each has allocation,
# world_id, reader_jobs={initial: directory, evidence: directory, strong: directory},
# and artifacts={every one of the 26 role names above: retained file path}.
prepare_manifest(
    "design/recovery_r1/STUDY_REGISTRATION.json",
    world_path_specs,
    "private/recovery_r1_evaluation/development_manifest_001.json",
)
```

Manifest preparation only reads and hashes existing files. It does not attest actual reader execution or qualify any world for analysis. `run_manifest` performs that later validation. Both helpers refuse to overwrite previous outputs.

Run actual LOO:

```bash
python src/run_recovery_r1_development.py \
  --manifest private/recovery_r1_evaluation/development_manifest_001.json \
  --output-dir private/recovery_r1_evaluation/development_attempt_001
```

## 4. Exact revalidation and leakage boundaries

Before any fit, the actual runner verifies the complete artifact and input-directory raw hashes. It invokes the **unchanged actual three-stage `prepare_v92_reader_sequence.finalize`** into a new retained verification directory. The re-created packet must equal the original packet, and the re-created assembly receipt must equal the retained receipt. No alternative fixture assembler or inferred semantic repair is used.

The baseline is the exact final `strong_output` object, including its explicitly supplied equal tail, zero/one values, reasons, evidence references and row order. It is not the first-stage output, an independently reconstructed approximation, or an intentionally restricted baseline. The finalizer verifies that strong GPT saw the same full archive and exact evidence bytes as the residual arm. Recorded configuration does not independently attest provider identity or token/cost equality.

The runner then redoes the entire evaluation join and requires exact equality of evaluation labels, fit labels and join receipt. The selected targets must bind the same R1 study, development allocation, phase, registration and opaque world. Author/auditor execution identities cannot be reused as the three measured reader contexts.

For each held-out world, the fitter receives only the other worlds' public prediction packets and their minimal fit labels. The predictor receives only the fitted model and held-out public prediction packet. The held-out labels and all independent audit annotations are supplied only to scoring. Every world is held out once; the known labels of one world are never used to fit that world's model.

The exact five public mode names and engine mapping are:

| Reported mode | Unchanged engine configuration |
|---|---|
| `full` | `full` |
| `calibration` | `calibration_only` |
| `no_relations` | `no_relations` |
| `untyped` | `untyped` |
| `time_agnostic` | `time_agnostic` |

Every actual fit uses the unchanged default hyperparameters. No mode or threshold is selected here. The runner saves the full model, every final coefficient and every retained optimizer-candidate coefficient. Optimizer failure and the engine's exact-identity fallback remain visible. A raised error produces a failed attempt and leaves all completed earlier folds/modes in place; it is not converted into an invented success.

## 5. Reported quantities

Each held-out world has a separate inherited strong-GPT score and a score for every fixed mode. The primary proper probability scores are multiclass Brier and log loss, first averaged equally over observed fields in a world and then equally across worlds. These measure the entire probability distribution, including uncertainty; they are not F1 or a claim that a personal fact is publicly proven.

All thresholds `[0.0, 0.5, 0.7, 0.9, 0.95]` remain visible:

- **Named-value recovery:** correct emitted concrete values divided by the whole truth-assessable 35-cell grid, with missing truth kept explicit. World recovery is averaged equally across worlds.
- **Known-label precision:** pooled correct named emissions divided by pooled named emissions whose truth is available.
- **All-emission precision:** undefined when any named emission has missing truth. The lower/upper precision bounds remain reported. Zero emissions also have undefined precision, never 100%.
- Correct `__OTHER__` and `__NOT_APPLICABLE__` categories contribute to category accuracy and proper scores, but not named-value recovery.

The five independent public-entailment strata are reported separately, including per-world proper scores and policy rows. An empty or truth-unassessable stratum has undefined scores. Its aggregate records the number of worlds with truth-assessable cells; empty worlds are not silently treated as zero-recovery observations.

For each method, top-1 changes are divided into repaired, broken, changed-but-still-wrong, unchanged-correct, unchanged-wrong, and changes/unchanged answers with missing truth. Counts are also broken down by field and independent public-entailment stratum. Unknown truth is not labeled repaired or broken. A correct top-1 guess need not be publicly entailed.

All per-query ledgers, labels and fold artifacts are private evaluation outputs. Public release should use reviewed aggregate summaries and safe source artifacts; the runner is not a publication or upload tool.

## 6. Limits and next legitimate use

The actual path can be used only once real independent authors/auditors, post-seal targets, and the three real low-effort reader stages exist. The supplied engineered fixtures test boundary behavior and computation; they do not validate the authenticity or semantic quality of any actual run. No missing historical V9/V9.2 data or result is reconstructed from its aggregate status.

The current implementation does not choose a threshold, freeze a final fitted method, unlock selection/confirmation, certify non-regression, complete dense C1 labels, conduct new real-person profiling, or establish the requested 20-point improvement. Those are separate evidence requirements. This runner supplies a repeatable diagnostic comparison without changing the denominator or reusing a held-out world's labels in its fitter.
