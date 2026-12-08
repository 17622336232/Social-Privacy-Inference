# Incremental answer reliability diagnostic

This directory contains a read-only audit of the frozen V6 confirmation and a
small, prereview-gated diagnostic runtime. It is not a new dataset version, an
expansion decision, a replacement of historical scores, or a validated method
advantage.

## Deliverables

- `HISTORICAL_RELIABILITY_AUDIT_zh.md` explains observed extraction, attribution,
  temporal, expression and abstention behavior, and the unresolved causes.
- `HISTORICAL_AUDIT_SUMMARY.json` contains safe aggregates from 192 old questions
  and 960 actual final outputs; item-level material stays private.
- `protocol.json` and `PROTOCOL_zh.md` fix the intact-batch rule, 12 new initial
  identities, fair revision permissions, costs, outcome transitions and limits.
- `patch_engine.py` versions original predictions and applies explicit changes
  without a truth oracle. Literal quotation checks do not certify entailment.
- `diagnostic_runtime.py` prepares and verifies reader jobs; it never invokes a
  model or accesses a truth/support file.
- `evaluate.py` is a separate evaluator with the unchanged historical strict
  matching rule and value-specific support mapping.
- `SCHEMAS.json` exports prediction, preparation and patch schemas for 96 items.
- `test_incremental.py` defines the 22 historically passed abstract fixture
  checks. Their original execution receipt remains private. These checks do not
  measure model performance.
- `audit_history.py` reproduces the historical inventory and 960-output
  deterministic score/support differential check without new model calls.

The residual preparation condition is a candidate evidence workflow. Its
incremental interface is an experimental control, not by itself a new inference
algorithm. Any eventual advantage must survive equally revisable ordinary and
free controls and separate evidence-quality checks. The earlier active-join
symbolic prototype remains unactivated.

## Execution interface

Set `REPO_PATH`, `READER_SOURCE` and `RUN_PATH` to explicit absolute locations.
`RUN_PATH` must be a new directory under
`private_runs/direction_correction_20261208/incremental_method/`.

```bash
python diagnostic_runtime.py prepare \
  --repo "$REPO_PATH" \
  --reader-root "$READER_SOURCE" \
  --output "$RUN_PATH"
```

An independent reviewer reads the prepared protocol/code/input bindings and
produces a review file containing their actual `reviewer_id`, an explicit
`decision`, and the file SHA-256 of `PREPARED_FREEZE.json`. Only an `approve`
decision bound to the unchanged snapshot can seal it. A prepared snapshot or
blank receipt is not evidence of execution.

```bash
python diagnostic_runtime.py seal --run "$RUN_PATH" --review "$REVIEW_PATH"
```

The dispatcher then uses each ready `readers/<arm>/TASK.md` with the authorized
gpt-6.1-terra / low / fresh context configuration. D1 and D2 see no D0 or auxiliary
outputs. Every actual reader writes its output and reading receipt in its own
task directory. After completion, pass the actual identity supplied by the
dispatcher, not an invented local label:

```bash
python diagnostic_runtime.py finish \
  --run "$RUN_PATH" --arm "$ARM_ID" --agent-id "$ACTUAL_AGENT_ID"
```

After each ordinary/free/residual preparation has been validated, construct its
corresponding deferred final job:

```bash
python diagnostic_runtime.py advance --run "$RUN_PATH" --arm residual_patch
```

Use the same command with `ordinary_patch` and `free_patch`. These final stages
receive the exact actual preparation outputs, not a summary rewritten by the
coordinator. All patch conditions receive the same original D0 ledger and may
change any field.

After all registered identities and complete outputs are sealed, score offline:

```bash
python evaluate.py \
  --run "$RUN_PATH" \
  --frozen-score-manifest "$FROZEN_SCORE_MANIFEST" \
  --support "$FROZEN_SUPPORT_PATH" \
  --output "$PRIVATE_SCORE_DIRECTORY"
```

The frozen evaluator creates full private results and a separate aggregate JSON.
Its `--public-output` option still includes continuation records and optional
provider usage objects from private receipts. Keep that output private until a
separate publication projection reduces it to approved aggregate fields; do not
publish it directly. The frozen code remains unchanged for the current diagnostic.
The evaluator will not open truth before checking that the registered execution
is complete, and will not accept changed frozen truth/support files.

Use the separate `public_projection.py` for the frozen evaluator's aggregate:

```bash
python public_projection.py \
  --aggregate "$PRIVATE_SCORE_DIRECTORY/AGGREGATE_RESULTS.json" \
  --output "$PUBLIC_AGGREGATE_PATH"
```

This projection preserves score statistics while reducing continuation records
to counts and provider usage to an explicit numerical token-field whitelist. It
does not replace the original private aggregate or modify the frozen evaluator.

Validation errors must remain visible. The runtime rejects an invalid output
instead of treating it as an unchanged baseline. Do not repair answers after
scoring or add new identities to rescue a result. If a condition cannot produce
a valid complete output within its assigned identity, preserve the raw failure
and report that the planned complete comparison could not be computed; do not
claim zero damage or quietly drop its questions.

## Existing prepared run

`diagnostic_r1` was prepared with 9 ready jobs and 3 deferred jobs. Its preparation
receipt binds code and original inputs. Research prereview and any actual reader
dispatch are recorded separately by the coordinator; preparation itself makes
zero profile calls. Subsequent execution status must be read from that run's
actual seal, dispatcher records, receipts and `COMPLETED.json` files rather than
inferred from this README.

## Reproducible checks

```bash
python -m unittest -v test_incremental.py
```

The tests cover revision of already answered fields, abstention, exact retention,
source/quote matching, stale versions, complete field coverage, budget rejection,
free preparation flexibility, all nine C/W/A transitions and conditional support
mapping. The runtime does not certify actual provider configuration solely from
a self-reported receipt: dispatcher identity/configuration records are necessary
and should be preserved with the run.
