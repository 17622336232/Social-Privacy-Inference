# Natural event-report validation — preparation only

Status: **prepared / not_executed / source_revision_002 pending independent
rereview**. Actual model readers: **0**. No paid API calls. The first independent
review and revision-001 rereview required revision. Both source snapshots and verdicts are retained;
a new source-bound passing review is required before `FREEZE.json`.

The [protocol](PROTOCOL_zh.md) registers a single small test of genuinely elicited
event probabilities versus independently elicited four-state joint reports.
The reader sees ordinary Chinese activity posts, **not** the generator's
likelihoods. The primary question is logical/reporting feasibility and partial
identification. Oracle mismatch is secondary and applies only to this explicitly
defined stochastic language generator.

Files:

- `generator.py`: exact finite joint law, language rendering, and oracle.
- `prepare.py`: single-draw private preparation, complete provenance, and jobs.
- `score.py`: receipt/freeze audit, failures, actual event LPs, independent joint
  comparison, proper scores, and prespecified sensitivities.
- `validate_preparation.py`: falsification-oriented instrument checks and
  byte-identical reconstruction; no model predictions are fabricated.
- `report_io.py`: strict duplicate-key rejection and exact Decimal/rational
  report meaning, including the symmetric registered mass tolerance.
- `execution_evidence.py`: real `response.task_name` binding, immutable
  parent-captured snapshots, transport ledger and reader self-report validation.
- `provenance.py`: append-only source revision and independently reviewed freeze.
- `validate_revision.py`: the original 15 groups plus R1-R6 and C1-C3 regressions.
- `REVISION_001_zh.md`: explicit prereader changes and unchanged data/contract.
- `validate_revision_002.py`: all previous groups plus RR1/RR2/C2 boundary
  checks and append-only chain checks, with no overwrite of old result files.
- `REVISION_002_zh.md`: rereview findings, exact changes and evidence limits.
- `PREPARATION_STATUS.json`: safe preparation counts, never execution evidence.

All paths below are relative to the project root. Preparation refuses overwrite:

```bash
python3 research_cluelink/metric_study_20261208/natural_report_validation/prepare.py \
  --output-root private_runs/metric_natural_report_validation_20261208
python3 research_cluelink/metric_study_20261208/natural_report_validation/validate_revision_002.py \
  --root private_runs/metric_natural_report_validation_20261208
python3 research_cluelink/metric_study_20261208/natural_report_validation/score.py \
  --root private_runs/metric_natural_report_validation_20261208 --split test
```

The last command is a status check until actual root-scheduled reader receipts
exist. After independent review, the root can lock the unchanged prepared files:

```bash
python3 research_cluelink/metric_study_20261208/natural_report_validation/prepare.py \
  --output-root private_runs/metric_natural_report_validation_20261208 --freeze-existing \
  --review-file private_runs/metric_natural_report_validation_20261208/independent_rereview_002/REVIEW.json
```

It must not treat job directories as executions. `DISPATCH_TEMPLATE.md`
contains the root's exact shared instruction. An execution needs an actual
dispatch record, exact model configuration, original output and reader receipt;
the receipt is a self-report, not cryptographic provider authentication.

The example rereview path above must be replaced with the actual saved review;
no passing review has been fabricated. The passing review must have `verdict:
"pass"`, `created_utc`, `resolved_issue_ids` covering R1-R6 and RR1/RR2, and a
`reviewed_snapshot` binding `source_sha256`, `source_revision_sha256`, and the
original `prepared_manifest_sha256`. The old revise verdict cannot authorize a
freeze. The original registration and preparation manifest remain unchanged;
`ACTIVE_SOURCE_REVISION.json` identifies their explicit new source binding.

## Parent execution record: available evidence only

The root can observe its actual `collaboration.spawn_agent` request, returned
identity, completion response and collected artifacts. The interface does not
provide the child's complete tool/file-access log. **Do not fill or generate
`tool_log_audit_status: "passed"`.** Current records state:

```json
{
  "dispatch_evidence_level": "root_observed_tool_request_and_returned_identity",
  "tool_log_availability": "unavailable",
  "file_access_evidence": "reader_self_report_only",
  "independent_file_access_audit": "not_performed",
  "observed_forbidden_file_accesses": []
}
```

This is a field example, not a real execution record. An empty observed list
means no forbidden access was observed, not proof that none happened. A valid
self-reported whitelist is labelled `passed_as_self_report`. Numeric results
remain explicitly `access_unverified`; observed or self-reported forbidden
access still fails the execution.

Every real `dispatches.json.records` entry additionally contains:

- `stage_id`, actual `agent_id`, exact `model`/`reasoning_effort`/`fork_turns`,
  `dispatched_utc` as a real timezone-aware ISO timestamp at or after freeze,
  and the frozen plan's `dispatch_message_sha256`.
- `spawn_observation_path` and `spawn_observation_sha256`. Store actual parent
  observations under `execution/<stage_id>/`. The JSON has `tool:
  "collaboration.spawn_agent"`, original `request` arguments, actual `response`,
  parent-extracted `returned_agent_id`, and `observed_utc`. Preserve the response
  object unchanged: its `task_name` is the canonical `/root/...` task identity.
  That identity must equal both `returned_agent_id` and `dispatch.agent_id`;
  its last component must match the requested task leaf. Missing, empty,
  unrecognized or inconsistent responses fail. Reuse across initial stages is
  checked from hash-verified saved response identities. Requested config and
  consistent saved records are not independent service authentication.
- `attempts`, an ordered array of one initial attempt and at most one transport
  continuation. Each has `attempt_index`, `same_agent_id`, `kind` (`initial` or
  `transport_repair`), `repair_reason` (null or
  `missing_or_invalid_json_transport`), `captured_utc`, `observation_path`/hash,
  and `output_snapshot_path`/hash plus `receipt_snapshot_path`/hash. Use explicit
  null path/hash for a missing file; never invent bytes. Paths stay under the
  stage's execution evidence directory and every snapshot is saved once.
- The initial attempt binds the same actual spawn observation. A transport
  observation preserves the actual `collaboration.followup_task` request and
  response, uses the same agent and exactly `TRANSPORT_REPAIR_MESSAGE` from
  `execution_evidence.py`, and occurs after the prior snapshot. No probability
  feedback, semantic re-elicitation or extra initial reader is permitted.
- `primary_output_attempt_index`, `primary_receipt_attempt_index`,
  `original_output_sha256`, and `original_receipt_sha256`. Selection is computed
  from the first syntactically complete snapshot of each file **among recorded
  parent-captured attempts**, even if that
  report later fails schema or probability checks. The scorer reads those
  immutable snapshots, not a replaceable last version of predictions.json.

A complete JSON file with duplicate keys, extra fields, unnormalized values,
missing rows or incoherent probabilities is not transport permission to get a
new answer. If only one file is incomplete, the other complete file must retain
its original bytes throughout the one allowed continuation. All original zero
probabilities, initial transport failures and unavailable reports are counted.

This first-complete rule and the continuation limit cover the parent's recorded
dispatch/attempt list only. The interface does not expose child intermediate
writes, internal retries, unreturned tool histories or complete files overwritten
before parent capture; no claim of complete internal-history observation is made.

For repeat audits use `validate_revision_002.py` without `--output` (stdout only),
or give a new output filename. It refuses to overwrite an existing result. The
older instrument JSONs and revision-001 reports remain historical artifacts;
do not rerun older result-writing entry points over those files.

The reader's unchanged TASK already requires the full receipt fields, including
`provider_usage`. That value is null unless a tool actually returned usage
separately. Calls are integer zero, not boolean false. `files_read` normalizes
only to the three permitted task-data files: TASK.md, INPUT.json and
OUTPUT_SCHEMA.json. This checks the declaration, not hidden operating-system
file accesses. Neither the parent record nor reader receipt is cryptographic
provider authentication.

Use the repository's existing NumPy/SciPy environment. The LP module is imported
read-only from `../joint_validation/event_bounds.py` and its hash is frozen. No
earlier input, score, threshold, or result is changed by this study.
