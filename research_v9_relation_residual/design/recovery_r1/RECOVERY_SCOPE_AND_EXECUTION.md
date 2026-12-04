# Recovery R1: new prospective corpus, preserved A01 semantics

R1 is a new study because the original V9/V9.2 private state could not be recovered. It is not a resumed run of w12, Method05, or the original seed commitments. Public GitHub commit `31cc22c263b54f0c3bfb60a11bbdbcf9313b3b68` was recovered with all 1,058 tracked blobs and 37 reachable commits; every tracked blob matched the GitHub tree. The complete public corpus contains w01–w06, or 300 authored actors. Later published counts and aggregate results are historical records, not recovered raw data.

The latest retrievable private archive contains 2,690 `research_v8` entries and no V9/V9.2 state. The known w12 archive blob was unavailable. Missing original world seeds, target randomization, raw newer worlds, reader outputs and fitting state cannot be reconstructed from hashes or aggregate tables. They may not be invented or used as R1 training data.

## New allocation and unchanged scientific endpoint

| Phase | Allocations | Worlds | Allocated actors | Targets after full seal |
|---|---|---:|---:|---:|
| Development | r1_w01–r1_w05 | 5 | 250 | 25 |
| One-use selection | r1_w06–r1_w08 | 3 | 150 | 15 |
| Locked confirmation | r1_w09–r1_w30 | 22 | 1,100 | 110 |
| Total | Independent R1 namespace | 30 | 1,500 | 150 |

These are allocations, not completed language or measured results. Each world uses the unchanged A01 generator/configuration: 50 actors, 300 posts, 750 comments. All seven profile fields, complete common ontology, five-target/35-cell task, 0.20 absolute named-recovery goal, precision rule, proper scores, matched strong GPT comparator, controls and world-cluster inference are retained. The exact scientific evaluation sections are mechanically checked against the original registration.

The original eleven generator/dependency files, original AGENTS, old registration and freezes remain unchanged. R1 passes its genuine `r1_wNN` allocation directly to the original `generate_world` function, which already accepts independent allocation labels. It does not alter or monkeypatch the legacy runner's w12–w30 allocation guard. The original structural schema and corpus version identify the unchanged generation semantics; the R1 study, allocation and versioned path bindings identify the new research cohort.

## Files and source closure

`STUDY_REGISTRATION.json` is the prospective R1 design. `SOURCE_CLOSURE.json` separates the unchanged original eleven hashes, the new runner and audit checker, and the additional existing `corpus_audit.py` dependency. The complete closure has 14 Python files. The reader adapter, learned methods, weights, evaluation runner and release policies use separate later freezes.

`src/corpus_recovery_r1.py` implements the R1 gate and calls the original generator, structural validator, information diagnostic, author packet/codec, public projection, full audit-input preparation, audit receipt finalizer, language seal and target ranking functions. `src/recovery_r1_public_audit.py` is an independently implemented mechanical full-350-cell checker. It does not supply missing cells or semantic judgments.

No actual private study seeds, actual R1 worlds, authored language, model audits, model readers, targets or measurements are created by the infrastructure task. The only generated structure is explicitly named `fixture_r1_a01_recovery_boundary`, outside both actual corpus directories. Its complete author serialization is an engineering roundtrip, not completed language.

## Root review and all-seed precommitment

Before any actual R1 draw, the parent/root must review the registration, new runner/checker and source closure. Actual world and target seed material must then be created privately: thirty independent 256-bit world seeds and thirty independent 256-bit target seeds, represented as 64 lowercase hexadecimal characters. No study seed belongs in source code, chat, command-line arguments, the public repository or a public artifact. The infrastructure runner does not create these seeds.

The private bundle schema is:

```json
{
  "study_id": "relation_residual_recovery_r1",
  "world_seeds": {"r1_w01": "<private 64-hex seed; all thirty keys required>"},
  "target_seeds": {"r1_w01": "<independent private 64-hex seed; all thirty keys required>"}
}
```

This is a schema illustration, not an executable partial bundle. Preserve the actual bundle in `private/corpus_recovery_r1/` with owner-only file permissions. Public commitment maps contain the SHA256 of each seed's UTF-8 string; every map contains all thirty allocations and all sixty commitments must be distinct. Historical original commitments cannot be reused or asserted to have been fulfilled.

`freeze_draft(root, commitments)` consumes hashes only and creates a `PENDING_ROOT_REVIEW_NOT_AUTHORIZATION` dictionary. It never approves itself. After actual inspection the parent/root records `root_review` with `reviewer: "/root"`, `reviewed_at` and a concrete `scope`, changes status to `ROOT_REVIEWED_RECOVERY_R1_FREEZE`, then recomputes `freeze_sha256` with `corpus_common.digest` over the entire freeze except that field. The freeze binds registration bytes, original freeze bytes, source-closure bytes, all current dependency bytes, configuration, ontology, the full-cell audit contract and all sixty commitments. The parent/root retains this separate reviewed receipt before using `generate`.

The `check-freeze` command verifies it without generating a world. Any later change to a bound file fails closed; changing a code file requires a prospective reviewed amendment, not silently rewriting a prior freeze. Original scientific files are never rewritten.

## Durable single draw and failure handling

The runner creates `draw_reservations/{allocation}.json` using `O_EXCL`, owner-only permissions and `fsync` **before** calling the original generator. An exception, failed validation or interrupted call leaves this reservation intact. Returned structure is saved before validation. Failure metadata retains the exception type and available structure without echoing exception text that could contain private seed material. Existing structures, author packets, failures, receipts or reservations prevent another draw.

The runner has no retry, seed-advance, resampling or accepted-difficulty loop. Logical failure may require a separately reviewed same-seed code repair, with original failure retained and a new explicit amendment/runner. It does not authorize selecting easier, harder or more favorable worlds by GPT scores, entropy, evidence coverage or method gains.

## Artifact paths and interfaces

Paths below are relative to `research_v9_relation_residual/`.

| Artifact | Path |
|---|---|
| Private retained world | `private/corpus_recovery_r1/worlds/{allocation}.json` |
| Single-draw reservation | `private/corpus_recovery_r1/draw_reservations/{allocation}.json` |
| Build binding receipt | `private/corpus_recovery_r1/build_receipts/{allocation}.json` |
| Complete original author packet/views | `private/corpus_recovery_r1/authoring/{allocation}/` |
| Public language | `data/corpus_recovery_r1/{world_id}/{language_version}/archive.json` |
| Full audit artifacts | `private/corpus_recovery_r1/audits/{world_id}/{language_version}/` |
| Materialization, original author artifacts and seal | `private/corpus_recovery_r1/receipts/{world_id}/{language_version}/` |
| Exactly one target selection | `private/corpus_recovery_r1/target_selection/{world_id}.json` |

`language_version` is `v001`, `v002`, etc. A revision preserves all prior language and actual audit failures and needs a concrete input-consistency repair explanation; reader scores may not guide a revision. No version may replace existing files. Language cannot be revised after target selection.

The callable integration gates are `validate_freeze(root, freeze)` and `require_registered_world(root, freeze, world)`. The latter verifies the original logical validator, genuine R1 allocation, retained exact world bytes, build receipt, reservation and seed commitment. Reader preparation uses the public language and sealed target selection, without private truth as predictor input. Selection and confirmation readers remain locked by their independent release rules.

## Full original authorship, independent audits and seal

`materialize` applies the original full-schedule language validator and strict public projection. Only opaque identities, record text, timestamps and author/host/reply metadata enter the public archive. Mechanical completeness is explicitly not actual authorship or semantic validity.

`audit-inputs` invokes the original complete public and private audit packet preparation, retains its original public packet, and adds the prospective full-cell mechanical contract to a separate R1 public input. It recomputes the input hash before any auditor execution. Public audit sees no truth, targets, seeds or result information. Latent audit sees the complete original consistency/knowledge/disclosure/time contract. Both must actually read every record in fresh independent contexts.

The `seal` command accepts artifacts of already performed external executions. It never launches or impersonates authors/auditors. The configured receipt fields are:

```json
{
  "model": "gpt-6.1-sol",
  "reasoning_effort": "high",
  "fork_turns": "none",
  "fresh_context": true,
  "completed": true,
  "execution_id": "<actual execution identity>",
  "input_sha256": "<canonical digest of exact saved input JSON>",
  "output_sha256": "<canonical digest of exact saved output JSON>"
}
```

This illustrates the required receipt schema, not an executed receipt. Preserve raw files and their raw hashes separately in the actual launch/read accounting. For authors, the saved actual input JSON and execution receipt must additionally bind `writer_packet_sha256` to the complete original packet. The author receipt requires `full_input_read: true` only when the execution actually read the full content, and `archive_sha256` for the materialized language. Author `output_sha256` is the canonical digest of the original ordered JSONL row list. The original dictionary codec may resolve record-ID aliases only; it must preserve every prose character. Reprojection from that actual original output must equal the public archive exactly.

For each auditor, `input_sha256` binds the complete saved audit input (including its internal `audit_input_sha256`), and `output_sha256` binds the actual saved output. The original audit finalizer checks exact record coverage, no duplicate reviewed IDs, matching archive, configured model/effort and passed status without blocking issues. The new checker additionally rejects missing or duplicate actor/field cells, unknown enums and invalid citation IDs; it cannot determine whether a judgment is semantically true. Author, public auditor and latent auditor require three distinct actual execution IDs.

Failed/partial external attempts must remain at their original input/output paths. The seal writes its accepted copies only after every mechanical gate passes. It cannot manufacture or repair failed semantic judgments. No model audit is reported as human realism validation.

## Original uniform target algorithm

After the exact language seal, the runner rechecks stored author/audit artifacts and invokes the **unchanged** `corpus_targets.select_targets`. The per-world independent private target seed is checked against the pre-world commitment. Ranking still uses the original protocol version, private target seed, opaque world ID, exact archive hash and actor ID. Five are selected over all fifty genuinely authored actors. No prediction, support annotation, gold profile value or graph label enters ranking.

The resulting selection binds `study_id`, `allocation_id_private`, phase, language version, corpus freeze and registration bytes; its final `selection_sha256` is recomputed. One exclusive output file prevents replacing targets. Confirmation selections carry `LOCKED_PENDING_SEPARATE_METHOD_FREEZE`; creating them does not authorize a confirmation model run.

## Verification and current limits

`test_corpus_recovery_r1.py` uses temporary directories, deterministic public fixture tokens and mocked actual-allocation generator calls. It checks pending-review rejection; 60 complete/distinct commitments; seed, registration and source mismatch; failed/interrupted single-draw preservation; fixture isolation; receipt freshness; unchanged target ranking; pre-seal and wrong-seed rejection; partial-audit rejection; and independent execution contexts. These are engineering tests, not measurements.

The independent original-generator fixture passed logical validation at 50 actors/300 post slots/750 comment slots. Both full original writer views and dictionary views roundtripped exactly. It produced zero actual language, audits, selected study targets or readers. `ENGINEERING_CHECKS.json` records the observed checks and their limits.

The remaining authorized work is real seed commitment after root review, actual retained world draws, complete original model authorship, two genuine full audits per version, sealed target selection, the actual matched reader sequence, development/selection/confirmation under separate freezes, and evidence-faithful paper/results updates. Infrastructure completion cannot be reported as the 1,500-person dataset or a 20-point improvement.
