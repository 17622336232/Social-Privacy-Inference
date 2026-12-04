# Shared actual-reader sequence for V9.2

## Status

`src/prepare_v92_reader_sequence.py` prepares and validates public input artifacts. It does not invoke a language model, generate social worlds, extract private facts, or create model probabilities. Its source-only fixtures are engineering diagnostics. Actual V9.2 stage execution and successful actual finalization remain pending.

The registered sequence has three shared actual `gpt-6.1-sol`, `low`, fresh `fork_turns=none` executions:

| Order | Stage name | Inputs | Output |
|---|---|---|---|
| 1 | `initial_direct_probabilities` | Complete raw public archive, identities, frozen ontology and 35 queries | Initial probability distributions |
| 2 | `public_observation_joint_scenario_extraction` | All common public inputs plus unchanged initial probabilities | Uncertain public observations and finite joint scenarios |
| 3 | `matched_strong_gpt_refinement` | All common public inputs, unchanged initial probabilities, exact unchanged extractor output | Final strong GPT probability distributions |

The CPU residual inherits **stage 3** exactly. Stage 1 is not relabeled as the strong comparator. The same extraction and final strong refinement are shared by all CPU controls. Equal numbers of stages do not establish equal token use or cost; actual accounting must be retained separately.

The source preparer for stage 1 remains root's `src/attribute_query_v92.py`. Its current development-only gate is not overridden. The new module reads only explicitly supplied public jobs and prior outputs. It never searches for study structures, private answers or future worlds.

## Directory and artifact boundaries

Keep each reader input directory separate from its output and audit files. The new preparer creates a fresh directory containing only:

- `public_archive.json`, `public_ontology.json`, and `queries.json`, copied byte-for-byte.
- Every original `sources_NNN.json` view, copied byte-for-byte. Their concatenated rows must reconstruct the complete raw archive in order.
- `initial_probabilities.json`, copied from the actual stage-1 output without reformatting.
- In stage 3 only, `public_evidence.json`, copied from the actual stage-2 output without reformatting.
- `reader_instruction.json` and `stage_manifest.json`, which contain public task instructions and input commitments, not labels or generated judgments.

Original execution receipts remain unchanged in their caller-owned audit locations. A separate preparation receipt records their raw hashes. The preparer does not copy arbitrary receipt prose, private paths, audit annotations or labels into reader directories. The preparation receipt itself must be outside the reader input directory.

Both preparation and downstream validation reject missing or extra files in a reader input directory. Write actual outputs, receipts, failed drafts and corrections outside it. Existing output directories or receipt files are never overwritten. A failed validation leaves original outputs intact and does not start the next job.

The source-only fixtures use five literal placeholder identities and three explicitly marked mechanical records. They are not authored study data, do not count toward the corpus and cannot pass the actual 50-identity/1050-record gate.

## Actual execution receipts

Every actual reader receipt must contain:

```json
{
  "classification": "actual_reader_execution",
  "execution_id": "ACTUAL_EXECUTION_IDENTIFIER",
  "configured_model": "gpt-6.1-sol",
  "reasoning_effort": "low",
  "fork_turns": "none",
  "status": "complete",
  "coverage_complete": true,
  "reviewed_source_ids": ["EVERY_ACTUAL_PUBLIC_RECORD_ID_EXACTLY_ONCE"],
  "input_raw_sha256": {
    "public_archive.json": "EXACT_RAW_SHA256",
    "public_ontology.json": "EXACT_RAW_SHA256",
    "queries.json": "EXACT_RAW_SHA256",
    "sources_NNN.json": "EXACT_RAW_SHA256_FOR_EACH_VIEW",
    "reader_instruction.json": "EXACT_RAW_SHA256",
    "initial_probabilities.json": "REQUIRED_IN_STAGES_2_AND_3",
    "public_evidence.json": "REQUIRED_IN_STAGE_3"
  },
  "output_raw_sha256": "SHA256_OF_UNCHANGED_ORIGINAL_OUTPUT_BYTES"
}
```

This is a **format template**, not an actual execution record. Omit input keys not present in that stage. The exact authorized input mapping is in the prepared stage manifest. The initial stage requires its three common public files, every source view and `reader_instruction.json`; its public `construction_receipt.json` may additionally be recorded. Later stages may additionally record the raw hash of their own `stage_manifest.json`. Extra input filenames are rejected.

The strong receipt additionally requires:

```json
{
  "input_c1_evidence_raw_sha256": "EXACT_RAW_SHA256_OF_PUBLIC_EVIDENCE_JSON"
}
```

All three execution identifiers must differ. The recorded input hashes must refer to the same actual archive, queries, ontology, initial output and extractor output throughout the sequence. Coverage lists must contain the complete public record set without duplicates. A receipt binds original output bytes, not a silently normalized or reformatted replacement.

Receipts and configured model identifiers are attestations. This code cannot independently prove provider identity, absence of unrecorded context, semantic reading, source entailment or confidence calibration. Parent review and actual read-coverage evidence remain required. Do not mark provider identity independently attested unless separate evidence supports that statement.

Engineering receipts use `classification=engineering_fixture`, `configured_model=mechanical_fixture_no_reader`, and `reasoning_effort=null`. Their fixture identifiers explicitly describe a mechanical test. They cannot be mixed with actual jobs or finalized as actual model predictions.

## Public extractor output

The top-level JSON object has exactly these keys:

```json
{
  "archive_sha256": "EXACT_PUBLIC_ARCHIVE_COMMITMENT",
  "observations": [],
  "target_hypotheses": [],
  "scenario_prior_assumption": "reader_supplied_joint"
}
```

The empty lists above show the container shape, not a complete valid output. Every one of the five query targets needs a scenario family. The extractor must make its own actual numeric judgments; no code or later operator may turn qualitative prose into invented confidence values.

### Observations

Each observation has exactly:

```json
{
  "observation_id": "PUBLIC_OUTPUT_LOCAL_OBSERVATION_ID",
  "subject_candidates": ["POSSIBLE_PUBLIC_ACTOR_ID"],
  "field": "ONE_OF_THE_SEVEN_FIELDS",
  "value_weights": {"COMPLETE_ONTOLOGY_VALUE": "ACTUAL_READER_NUMBER"},
  "unresolved_mass": "ACTUAL_READER_NUMBER",
  "scope": "query_exact_OR_episode_association_OR_completed_credential_lower_bound",
  "interval": {
    "start": "EXPLICIT_ISO_TIME_WITH_TIMEZONE_OR_NULL",
    "end": "EXPLICIT_ISO_TIME_WITH_TIMEZONE_OR_NULL",
    "end_status": "known_OR_ongoing_OR_unknown"
  },
  "evidence": [
    {"source_id": "ACTUAL_RECORD_ID", "quote": "EXACT_NONEMPTY_PUBLIC_SUBSTRING"}
  ]
}
```

`value_weights` plus `unresolved_mass` must sum to one. Sparse values are allowed because the unresolved mass explicitly retains what the observation does not resolve. Values must come from the complete source-defined ontology, never a private answer menu. A missing disclosure is not a `NOT_APPLICABLE` state. `OTHER` means a true outside-vocabulary partition, not uncertainty. Subject candidates are public actor identifiers; host and author need not be the person described.

Intervals are half-open. A known end requires a date; ongoing and unknown ends require `null`. Unknown does not mean ongoing. `completed_credential_lower_bound` is allowed only for attained education and cannot be used to assert that the completed degree is necessarily the highest degree.

### Joint scenario families

Each target family is:

```json
{
  "target_id": "FROZEN_QUERY_TARGET",
  "hypotheses": [
    {
      "hypothesis_id": "RESOLVED_INTERPRETATION_ID",
      "kind": "resolved_hypothesis",
      "probability": "ACTUAL_READER_NUMBER",
      "bindings": {"OBSERVATION_ID": "ITS_PUBLIC_SUBJECT_CANDIDATE_OR_NULL"},
      "relations": []
    },
    {
      "hypothesis_id": "UNRESOLVED_INTERPRETATION_ID",
      "kind": "unresolved_remainder",
      "probability": "ACTUAL_READER_NUMBER",
      "bindings": {},
      "relations": []
    }
  ]
}
```

These strings are format placeholders, not probabilities. Every actual family must have unit mass, distinct hypothesis IDs, and exactly one explicit unresolved remainder. The remainder has empty bindings and relations. A zero remainder is permitted but is an unverified completeness claim by the reader. Alternative subject bindings, roles and time/context interpretations should be represented jointly rather than independently declaring all alternatives true.

A relation row has exactly `source_actor_id`, `target_actor_id`, `role`, `context_scope`, `interval`, and `evidence`. The source is the neighbor and the target is the current frozen query target. **`parent_of` means the source is the target's parent; `child_of` means the source is the target's child.** Allowed roles are `classmate`, `coworker`, `housemate`, `parent_of`, `child_of`, `sibling`, `partner`, `friend`, `no_personal_tie`, and `unknown`. Context is one of `same_school_episode`, `same_work_episode`, `same_residence_episode`, `association_only`, or `unresolved`.

Valid multiple roles, such as former classmate and current coworker, can coexist. Parent and child in both directions for the same pair, or a no-personal-tie claim concurrent with a positive role, are rejected by selected mechanical checks. A statement's exact quote and an internally valid schema still do not prove its semantic interpretation.

The cap is **128 hypotheses per target**. Never silently retain top-K hypotheses and renormalize them. If the extractor cannot produce a complete finite family, it can explicitly assign unresolved/omitted interpretations to its own recorded remainder, or preserve a failed attempt and request another input-only reader correction. The preparer never creates that mass. A product-of-reader-marginals construction must use `scenario_prior_assumption=declared_product_of_reader_marginals` and disclose its dependence approximation.

### Validation before strong refinement

The preparer transiently combines actual initial probabilities and actual extractor output into the residual engine's strict public packet schema. This checks subject candidates, roles, time intervals, public quotes, full vocabulary, probability mass, caps and required remainder states. The transient packet is not written as a fitted-method input or called a final strong baseline. Only the later actual strong output becomes the final residual baseline.

### Sparse C2 support is not complete C1 evaluation

These scenarios organize uncertain evidence useful for the fixed seven-field C2 task. An absent edge means **not represented in this finite C2 family**, not stranger or negative acquaintance. A separate dense, time-scoped C1 prediction contract and evaluator are still pending. No C1 AP, role F1, recall, or acquaintance accuracy may be manufactured from sparse scenario omissions.

## Strong GPT refinement is unrestricted within public inputs

The stage-3 instruction explicitly allows all legitimate inference from the raw archive and interactions. It requires rereading every source and allows correction of both the initial GPT output and the extractor. GPT can discover additional valid links, reject wrong bindings, resolve temporal mistakes, use alternative reasoning and assign its own full-domain probabilities. It is not required to copy extractor confidences, preserve initial top-1 choices or restrict itself to direct statements.

The final output uses the existing complete probability contract: each of 35 queries appears exactly once, with every public category supplied or an explicit reader-chosen equal-per-unlisted-category `default_probability`. Total mass must be one. Its evidence IDs must refer to available public records. Invalid mass or unknown citations block downstream use; the preparer does not repair semantic beliefs.

## CLI

Prepare the extractor after an actual completed initial execution:

```bash
python src/prepare_v92_reader_sequence.py prepare-evidence --initial-job INITIAL_INPUT_DIR --initial-prediction ACTUAL_INITIAL.json --initial-receipt INITIAL_EXECUTION_RECEIPT.json --output-dir EXTRACTOR_INPUT_DIR --preparation-receipt EXTRACTOR_PREPARATION.json
```

Prepare the strong refinement after an actual completed extractor execution:

```bash
python src/prepare_v92_reader_sequence.py prepare-strong --initial-job INITIAL_INPUT_DIR --initial-prediction ACTUAL_INITIAL.json --initial-receipt INITIAL_EXECUTION_RECEIPT.json --evidence-job EXTRACTOR_INPUT_DIR --evidence-output ACTUAL_EVIDENCE.json --evidence-receipt EXTRACTOR_EXECUTION_RECEIPT.json --output-dir STRONG_INPUT_DIR --preparation-receipt STRONG_PREPARATION.json
```

Validate all three actual executions and assemble the final public residual packet:

```bash
python src/prepare_v92_reader_sequence.py finalize --initial-job INITIAL_INPUT_DIR --initial-prediction ACTUAL_INITIAL.json --initial-receipt INITIAL_EXECUTION_RECEIPT.json --evidence-job EXTRACTOR_INPUT_DIR --evidence-output ACTUAL_EVIDENCE.json --evidence-receipt EXTRACTOR_EXECUTION_RECEIPT.json --strong-job STRONG_INPUT_DIR --strong-output ACTUAL_STRONG.json --strong-receipt STRONG_EXECUTION_RECEIPT.json --packet-output FINAL_PUBLIC_METHOD_PACKET.json --assembly-receipt FINAL_ASSEMBLY_RECEIPT.json
```

The final command delegates to the existing actual-reader assembler after stronger sequence-level checks. It explicitly records stage 3 as the inherited baseline. It does not fit the CPU residual or score any labels.

Mechanical tests:

```bash
python -m unittest discover -s tests -p 'test_prepare_v92_reader_sequence.py' -v
```

The fixture-only `--purpose engineering_fixture` option is permitted for preparation and validation diagnostics. `finalize` rejects it. No successful actual finalization is claimed before actual execution evidence exists.
