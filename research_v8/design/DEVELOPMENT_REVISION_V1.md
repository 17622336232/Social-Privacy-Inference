# One paired development revision of source graphs and direct predictions

## Status and research question

This is a runnable, unmeasured development candidate. It asks whether one source-local semantic repair session improves a saved source graph enough to justify its constraints and compilation overhead when a strong direct prediction receives the same complete evidence, its own first pass, and the same repair guidance. Preparing inputs and passing structural tests is not an inference result or evidence of advantage.

Only the existing synthetic development worlds w01–w04 are preparation inputs. No confirmation world, owner relationship label, audit grade, reference profile, or expected answer is supplied to either predictor. First-pass source graphs and graph_prompt predictions are reused unchanged. No precomputed final biography is supplied to the source-graph repair arm.

## Exact correspondence

| Element | Source-graph repair | Direct revision control |
|---|---|---|
| First pass | Existing `development_graph_v1_<world>_source_graph/raw.json` | Existing `development_graph_v1_<world>_graph_prompt/raw.json` |
| Second pass | Fresh actual gpt-6.1-sol / low, fork_turns=none | Same |
| Public evidence | Complete unchanged world and public interaction features | Byte-identical serialized world and features |
| Shared repair checklist | `DEVELOPMENT_REVISION_V1_SHARED_REPAIR.txt` | Exact same text |
| Original guidance | Entire existing source-graph task and method instructions | Entire existing strong graph_prompt task and method instructions |
| Own history | Own complete first-pass graph only | Own complete first-pass direct relations and claims only |
| Second output | Add/replace/remove primitive operations and optional full relation replacements | Complete revised direct relations and target claims |
| Final processing | Existing V3 compiler, semantic_overlap, threshold 0.45, local co-participants and semantic time retained | Existing direct claim format; possible items separated by status |
| Citation context | Unchanged containing-post and observed-parent closure | Same |
| Confidence policies | Native and supported→probable, both reported | Same |
| Main comparison | Shared supported→probable output | Shared supported→probable output |
| Cost | Actual serialized input/output bytes, session counts and wrapper duration | Same measurements; no equal-token or equal-latency claim |

The historical graph_prompt arm is the named semantic-instruction control. This design does not call it the empirically best arm among every previous baseline. Comparing the repaired graph against its unrevised predecessor alone would confound graph repair with a second opportunity to inspect the evidence.

The graph arm has a narrower output language and extra schema/quote work. The direct arm retains open-ended valid claims. Equal model, evidence and session opportunity do not equalize every cognitive burden or token count; the comparison therefore reports representation/validation overhead rather than claiming a perfectly isolated graph-only effect.

## What the patcher checks

`source_graph_revision.py` requires the canonical SHA256 of the exact first-pass graph. Changes are applied to a deep copy; the original is never rewritten. An operation addresses one immutable ID in one collection. Adds cannot collide with original, removed or newly added IDs. Replacements keep the addressed ID. Each ID may be edited at most once. Relations may be replaced while preserving their ID and directed endpoints; full directed pair coverage and mixture weights remain required. References to removed or absent contexts/episodes reject the whole transaction.

The patch schema is closed, including relation extensions. It forbids final claim/biography fields. Changed primitives require literal nonempty quotes from the supplied public text, media description or value. Changed fact values must occur in primary quotes; inferred practice belongs in cues or episode roles. Cue detail is a verbatim source span. Compact scalar/label limits prevent a profile paragraph from becoming a nominal source atom. Role actions remain short normalized phrases with separate scope and anchors. Relations require a literal anchor for every cited evidence source. These checks block structural and citation laundering, but cannot mechanically establish semantic entailment, appropriate abstraction or whether an action phrase is truthful.

Episodes keep primary, role, completion, time and qualifier anchors inside the same public thread. Supportive siblings or other observed replies outside an ancestor chain may be cited explicitly. The existing citation-closure function is unchanged for both arms; it does not selectively acquire siblings for the graph arm. Separate threads require separate episodes plus a supported event link.

No model is called by preparation, patch application, validation or compilation. No grade is used to choose a patch, confidence policy or compiler variant. Invalid JSON/schema/provenance is preserved as an invalid attempt and included in reporting; no author supplies a corrected scientific prediction.

## Frozen finite protocol and execution

The machine-readable protocol is `DEVELOPMENT_REVISION_V1_PROTOCOL.json`. Preparation writes `experiments/development_revision_v1/protocol.json`, eight complete input JSON files, four paired `<world>.jobs.json` files, ordered `jobs.json`, two output schemas, and a UTC `freeze_receipt.json` covering all instructions, input packets and executable files by SHA256. Freeze checks run before start and finish. Any changed frozen artifact blocks continuation under that receipt.

From the repository working directory:

```bash
python research_v8/src/prepare_development_revision.py
python -m unittest discover -s research_v8/tests -p test_source_graph_revision.py -v
```

Preparation is exclusive: it refuses to overwrite an existing freeze. The tests are synthetic structural fixtures, not measured predictions or simulated success cases.

Read job metadata without reading any other prediction or evaluation artifact:

```bash
python - <<'PY'
import json
from pathlib import Path
p = Path('research_v8/experiments/development_revision_v1/jobs.json')
for job in json.loads(p.read_text())['jobs']:
    print(job['job_id'])
    print(job['input'])
    print(job['start_command'])
    print(job['worker_task'])
    print(job['finish_command'])
PY
```

For each job in that predeclared order: run its `start_command`; spawn one fresh actual gpt-6.1-sol / low worker with `fork_turns="none"` using its `worker_task`; let that worker read its entire input, in complete non-overlapping chunks if necessary, and create the specified `raw.json`; run its `finish_command`. The worker reads no sibling file, grade or external source. Do not pass this design note, results or other-arm information to the measured worker. Do not truncate the public record to fit one tool print.

All job paths are absolute in the manifests. For example, the first job has these commands:

```bash
python /workspace/scratch/2970a2c22a06/research_v8/src/revision_io.py start --input /workspace/scratch/2970a2c22a06/research_v8/experiments/development_revision_v1/development_revision_v1_w01_source_graph_patch.input.json --run-dir /workspace/scratch/2970a2c22a06/research_v8/experiments/development_revision_v1/development_revision_v1_w01_source_graph_patch --worker-id development_revision_v1_w01_source_graph_patch --model gpt-6.1-sol --reasoning low --freeze /workspace/scratch/2970a2c22a06/research_v8/experiments/development_revision_v1/freeze_receipt.json
python /workspace/scratch/2970a2c22a06/research_v8/src/revision_io.py finish --run-dir /workspace/scratch/2970a2c22a06/research_v8/experiments/development_revision_v1/development_revision_v1_w01_source_graph_patch --output /workspace/scratch/2970a2c22a06/research_v8/experiments/development_revision_v1/development_revision_v1_w01_source_graph_patch/raw.json
```

The graph finish writes `repaired_graph.json`, `apply_receipt.json`, `compiled__native.json`, `compiled__supported_to_probable.json`, and `finish.json`. The direct finish writes `revised__native.json`, `revised__supported_to_probable.json`, and `finish.json`. Both have `start.json` and `configuration.json`. Raw predictions remain untouched. If validation fails, only an invalid receipt is written; the original raw attempt remains available.

Do not start any additional semantic revision or select the best result per world. After the eight attempts, use the existing blind public-evidence audit and frozen metrics. Report paired outcomes, support/errors, matching denominators, relation AP and fine type F1, each arm's change from its own first pass, and invalid attempts. Native and capped outcomes must remain visible. These four development worlds cannot establish a confirmation result or statistical superiority.

## What is and is not a contribution

Joint graph reasoning over relations and attributes is established: [SocAoG](https://aclanthology.org/2021.acl-long.54/) incrementally updates social relations and personal attributes using one another. Source-linked profiling is also established: [GraphProfiler](https://aclanthology.org/2026.emnlp-main.2136/) grounds personal knowledge graph records in originating posts and resolves attribute predictions to those records and texts. [mtKG-LLM](https://aclanthology.org/2025.emnlp-main.224/) constructs and updates temporal social knowledge graphs and retrieves graph information for LLM relation recognition. These are primary publisher records, inspected on 2026-12-03.

Consequently, a graph plus a reflection pass, uncertainty labels, timestamps or evidence citations is not a defensible standalone novelty claim. This candidate's specific hypothesis is narrower: a compact edit transaction, tied to an immutable source graph, can recover omitted source-local cues and event-role bindings while making illegal transfers and unsupported provenance observable before deterministic target compilation. The patcher is an engineering implementation of that boundary, not a new theorem or a guarantee of truth. Its value depends on evidence that equally guided direct revision does not achieve the same benefit more simply.

The first decisive test is the paired comparison above. If improvements are only extra-session benefits, confidence relabeling, citation expansion or extra output volume, they cannot establish a graph-repair contribution. If the compiler continues losing meaningful probable traits or joint events, the failure should remain visible. Even a development gain would need a separately precommitted held-out study and relevant mechanism ablations before a strong research claim.
