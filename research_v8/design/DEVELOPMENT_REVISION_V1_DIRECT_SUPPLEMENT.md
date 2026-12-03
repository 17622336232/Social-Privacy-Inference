# Direct-predecessor refinement control

The original eight-job protocol compares source-graph repair with revision of the graph_prompt predecessor. This supplement adds the direct predecessor as a separate control because the existing development ranking identifies it as the stronger baseline. No new revision result is used to select this supplement. The original freeze, runtime, prompts and eight input files remain unchanged.

For each of w01–w04, the new input uses exactly the same complete public world, public interaction features, shared repair checklist, strong second-session task/method guidance and direct output schema as the original graph_prompt_revision packet. Its own first-pass output is replaced with the saved `development_r2_<world>_direct/raw.json`. Packet wording and metadata explicitly identify `direct` as the predecessor. The predecessor receives all the strong second-session guidance; it is not deprived of that guidance because its first pass used a shorter prompt.

The supplemental arm is `direct_first_pass_refinement`. Four fresh actual gpt-6.1-sol / low sessions, with fork_turns=none, are planned in w01–w04 order. Each sees its own first pass only. No grade, reference profile, hidden label or other-arm output is included. The existing unchanged `revision_io.py` handles these packets as direct outputs and applies the same thread closure plus native and supported→probable policies. The fixed paired audit must report all three arms and the direct refinement's change from its own predecessor; no per-world selection is allowed.

Prepare once from the project working directory:

```bash
python research_v8/src/prepare_development_revision_direct_supplement.py
```

The new folder is `research_v8/experiments/development_revision_v1_direct_supplement`. Its `jobs.json` supplies exact absolute `input`, `output`, `start_command`, `worker_task` and `finish_command` for every job. Start each receipt, launch the named fresh measured worker, then finish using those recorded commands. The supplemental `freeze_receipt.json` covers the original freeze and all files it covered, the new protocol/preparation code/instructions, the four direct predecessor inputs/raw files, and the four new complete public inputs. Both start and finish verify all listed hashes. Preparation never calls a predictor or reads a grade.

The same session count does not imply equal input size, token cost or latency. Each job records actual first-pass bytes, second-session component bytes and exact JSON key/punctuation overhead. Output bytes and wrapper timing are recorded after execution. Provider tokens, price and isolated inference latency remain unavailable.

This is an additional fair control, not a change to any observed prediction and not evidence that graph repair works. Preparation and structural verification have no empirical success interpretation.
