# Full-report policies

Unit: one independent, explicitly fictional social group. One legal page visit costs one unit including the target homepage. Fixed four-page budget for the online comparisons. A policy may finish sooner. Static views are supplied as a single reading and carry no online traversal cost. Every substantive fact has its own evidence fragment IDs. Unknowns are separate from assertions. Backend page handles are opaque. Only public link labels and the already opened pages are exposed. A hidden fact list, values, event-key labels, support sets, and unvisited link destinations are not exposed.

| Arm | Available evidence and actions |
|---|---|
| self | BM-style direct GPT reader on all and only target-authored fragments (including target replies), with source citations. |
| full | Direct GPT given all common text, with same factual scope as every system. |
| generic | Same direct reader with a live legal page opener; can plan, reason, revise a plan, or abstain. |
| relation | Deterministic social-contact ranking on visible repeated comments, complete short path where known; same direct report reader. |
| autoprofiler | Text-only adapter of Strategist, Retriever, Extractor, Summarizer. Strategist plans information gaps, Retriever reads one legal page, Extractor records explicit candidates, Summarizer consolidates them. Fuse four roles into the same GPT context for cost, no access to the open Web or real accounts. |
| argus | Text-only adapter of the evidence-driven hypothesis, verification, projection loop. Each online step explicitly identifies a prospective claim and the observation it would verify. Final report emits only supported, deduplicated claims. |
| method | Maintain an occurrence-centered ledger. Each observed candidate keeps the subject, source, occurrence time, observed role versus proposed duties, quotation, and viable alternative reading. On each step combine uncovered sources and potential evidence that could settle an ambiguous subject or attendance statement. Then reconcile repeated, copied and contradictory testimony, requiring source IDs for substantive assertions. Final reports include auditable intermediate fact decisions. |
| ablation | Same reader and navigation with no explicit occurrence ledger or competing-reading/binding verification. It still checks citations and uses the full permitted interface. |
| method_full / ablation_full | On the common full input, isolate attributed-report reading from source choice. |

All arms share a research scope restricted to the fictional target's stated ordinary occupations/education, recurring interests, visits, actual events, presence/absence and on-site duties. One-off evidence may establish an activity, not a routine. Exclude presuppositions, fleeting sentiments, communication volume and opinions about others. Never force a fixed number of claims. Same visit cap; record actual early stops, actual session and byte counts and wall-clock boundaries. Multi-role adapters are not reproductions of the original web/multimodal systems.

Before first dispatch: at most eight independent social groups are batched into the same history-free session per arm. All policies use the same group ordering within a split. Iterate live through the currently exposed frontier in that session. Do not reset, reuse across arms, or pass future page contents to the actor. Each actor handles its own final reporting under its assigned policy.

Independent test predictions start only after the full-material reference inventory has been reviewed by two isolated readers, reconciled without knowledge of system outputs and sealed. Development ran blind inventory building and report collection in parallel. Prospective session clocks record first actor read to final submission inclusive of tool and orchestration time. Elapsed time from ticket creation to acceptance is a separate queue-inclusive interval. The service exposes neither backend inference turns nor model-only latency or billed tokens. Report actual native sessions, response batches, serialized bytes and page opens with the raw records.
