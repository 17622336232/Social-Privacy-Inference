# Social-Privacy-Inference: current research instructions

## 2026-12-07 user correction takes precedence

The active new work is `research_cluelink/relational_probabilistic/README_zh.md`, `protocol.json`, and `method.json`. The user explicitly approves rebuilding around parent/hometown, classmate/school, roommate/residence, and colleague/workplace examples, allowing evidence-based probabilistic inference. Run a small actual validation before any expansion to 1500 evaluated target people. Do not require logical uniqueness, exhaustive counterexample elimination, shortest chains, or formal certificates. Faithful premises and correctness against frozen hidden truth remain required; plausible but wrong predictions remain wrong. Apply this change to new runs only, preserving all historical frozen results.

This pilot uses 32 focal target questions, four same-Full strong method arms, target-only and relation-masked diagnostics. Treat data signal and method improvement as separate gates, defined before prediction. Do not inflate target counts with supporting actors or claim researcher-seeded relation mechanisms as open discovery. Public synchronization remains limited to code, protocols, public synthetic texts and aggregate reports; `private_runs/` is excluded.

The current active continuation is documented in `research_cluelink/development_v3_context/CHARTER_zh.md`, `research_cluelink/development_v3_context/context04/protocol.json`, and `research_cluelink/STATUS.md` (2026-12-05). Read those files before extending this project. Also read `research_cluelink/development_v2/CHARTER_zh.md` and `research_cluelink/development_v2/protocol.json` when interpreting the completed earlier experiments. The previous development_v4 pilot and older Chinese drafts remain historical checkpoints.

## Current scope

- Build a mechanism-directed synthetic social-text benchmark for cross-account attribute inference. Dataset construction is part of the research contribution and must serve the declared clue-discovery and clue-assisted-inference questions.
- Use all commenters within a fixed observation boundary. The completed earlier studies compare target-only S0, conversations S1, and commenter-history S2 and retain complete original S2 material in both method stages and matched controls. The current context development instead uses a predeclared complete 20-account Full archive, shared by all arms; report it separately from S0/S1/S2 and do not invent missing target-only measurements.
- Develop SocialClue as descriptive open clue induction and ClueLink as source/subject/time/status-aware candidate extraction followed by inference. The induced taxonomy is not a compulsory inference menu.
- Validate a small development corpus with actual isolated model runs before scaling. Check both that valid clues exist and whether their use improves inference over strong controls. Preserve all outcomes, including zero or negative gains; do not change frozen evaluation data to select wins.
- The user requests a Chinese paper and a plain Chinese execution guide that another researcher can follow. Preserve the official ACL layout as far as Chinese typesetting permits and explain any CJK-specific adaptation.
- Existing V9/Recovery-R1 studies remain historical records. Do not relabel their outputs as results of the new direction or open their held-out predictions for development.

## Execution and saving

- Use existing authorized logged-in model access; no additional paid API usage or silent model substitution. Record actual configured model/session provenance and its limits.
- Work with fictional data and separately authorized static real validation. Public GitHub commits may contain code, protocols, synthetic public records, generic prompts, aggregate results and paper drafts. Keep private truth, private seeds, author packets exposing hidden truth, held-out answers, credentials and unauthorized real-person records out of public commits.
- The user explicitly requests timely synchronization to this repository. Commit concrete progress and truthful status at milestones without asking again for routine authorized updates.
- Multiple worlds mean independent social circles for preventing overlap and for group-level evaluation, not a requirement for a complex agent simulator.
