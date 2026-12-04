# V9.2 corpus implementation and review handoff

**Current status: executable isolated pipeline; A01 logical repair submitted for root review.** The original accepted source freeze was `design/v9_2/ROOT_SOURCE_CONFIG_FREEZE.json`, raw SHA256 `bfa070d43de68c860aec257b7ce17a5ca42df52c03070553b9a1989480627178`. The root's first retained actual w12 structural draw then failed the adult-career chronology validator. At the root's explicit direction, the child inspected only the offending birth, first-job and preceding-study dates, preserved the complete accepted source/design/freeze and failed artifact, and implemented the narrowly scoped A01 repair described in `amendments/A01_ADULT_CAREER_START/REPAIR_REPORT.md`. No probabilities, domains, endpoints or retained seeds changed. A01 has 26 passing fixtures and requires a new root-reviewed freeze plus a separate same-seed retry receipt before the actual retry. This child generated only disposable fixtures, did not read any actual private seed, unexposed future world or target selection, and did not retry actual w12. No actual V9.2 social language, fitted model, prediction or measured gain has been produced by this child.

The original scientific decision is retained in `design/V92_CORPUS_DESIGN_REVIEW.md`. The current normative registration is `design/v9_2/STUDY_REGISTRATION.json`. `SOURCE_REVIEW_MANIFEST.json` contains exact source/config/ontology/registration hashes and the executable fixture receipt. Its status is deliberately not an actual generation freeze.

## 1. Accepted and implemented

The remaining scheduled 19 worlds form a separately declared prospective cohort: **w12–16 development, w17–19 selection/calibration, w20–30 locked confirmation**. Each contains 50 actors, 300 post slots and 750 comment slots. The intended collection is 550 legacy actors plus 950 revised actors, with explicit generation-regime provenance. This is not a homogeneous new 1,500-person study, and the old confirmation endpoint has not been retroactively completed by the amendment. Authored counts must be updated only after actual complete language exists.

All original V9/V9.1 source and data remain untouched. The initial V9.2 implementation/config/registration are also retained under `revision_history/pre_context_exposure_correction/`. Fixture test attempts 01–04 and earlier fixture outputs are retained.

| File | Implemented responsibility |
|---|---|
| `src/corpus_v92_config.py` | Fixed designed mixtures; seven fields/scopes; complete world-independent public vocabulary |
| `src/corpus_v92_world.py` | Individual histories, typed dated relationships, K/G/D layers, exposure/schedule, final independent public identity permutation |
| `src/corpus_v92_validate.py` | Credential, chronology, identity, knowledge, context, route-permission and publication-boundary checks; descriptive information audits |
| `src/corpus_v92_authoring.py` | Complete private truth/permission/context/slot packet and bounded author views |
| `src/corpus_v92_codec.py` | Exact dictionary/table serialization; original-ID expansion that never rewrites authored prose |
| `src/corpus_v92_io.py` | Guarded actual build, disposable fixtures, public projection, independent audit inputs, seal and one-shot target-selection adapters |
| `src/corpus_v92_tests.py` | 23 counterexample and boundary fixtures, all passed in attempt04 |

The freeze covers the six new production modules and their transitive local import closure: eleven files total, including the unchanged legacy constants, common serialization, public projection, target-selection implementation and dictionary utility. A change in any imported source invalidates the freeze.

## 2. Population and disclosure semantics

Actors have individual birthdates, variable sibling gaps and explicitly dated education, residence and employment histories. Same-year generated biological siblings share a twin birthdate; other generated siblings have a feasible calendar gap. School attendance, incomplete study and actual attained credentials are distinct. Jobs start after the first tertiary episode, or secondary school if no tertiary episode exists. Any later masters/doctoral episode overlapping a job is explicitly continuing part-time study. Residence is distinct from work location. Nonemployment is an explicit state, not a missing record interpreted as a negative.

Relations are derived from actual compatible episodes. Classmates need not share birth year or eventual attainment; coworkers need not share occupation; family origin is not residence. Housemate residence references cover the actual coincident interval and do not imply present residence after the episode ends. Public actors, handles, names, record IDs and actor order are permuted independently from histories and family/cohort construction. No private ordinal or crosswalk enters the public schema.

The five layers have separate meanings:

- **H:** fictional history and relationships, for consistency.
- **K:** who knows a particular fact or relationship, and since when.
- **G:** a global prohibition on directly uttering a specific item. K is retained when G applies.
- **D:** separate speaker/field/route willingness for self statements, alter testimony, shared-context own statements and relationship statements.
- **P:** actual authored public language. Permissions and planned opportunities are not evidence that a statement was actually published.

The lack of a target's self-statement license does not cancel another person's valid testimony or that other person's own licensed fact. A globally restricted target fact cannot be directly smuggled into another person's wording. An independently licensed alter-own fact may still have statistical implications; G is not an information-theoretic secrecy guarantee.

Shared-context licenses name exact contexts, relationship knowledge receipts, reference intervals and contextual knowledge dates. One D draw applies to the speaker/item/shared route; a person does not get a fresh disclosure draw for each context. Context-specific own facts never authorize direct statements of an unlicensed target fact. `low_interaction_propensity` affects encounters only and is explicitly not a speech ban.

## 3. The pre-freeze exposure correction

The initial disposable fixture had 60 shared-context attempts. Of these, 44 selected a host/commenter pair with no eligible school/work context; 16 reached known matching own facts, 3 were blocked by G and 7 by D, leaving 6. None of those six had an independent speaker relationship-statement license. This was a structural mismatch between an intended social situation and an arbitrary sampled pair. It was not a GPT failure analysis or case-hardness filter. Exact diagnostics are retained in `PRE_REVISION_SHARED_FUNNEL_FIXTURE.json`.

The revised fixed process samples comment opportunities from **45% already-exposed familiar known contexts, 35% topical exposures and 20% general exposures**. Familiar context is the largest single route while topical/general routes jointly remain the majority. These are declared simulation choices, not empirical platform prevalence estimates.

In a familiar context, a 0.35 draw may invite speaker-own biography; an independent 0.25 draw may invite expression of the known relationship. Other comments retain the 0.08 shared-context invitation probability. The context and particular own fact are selected before G/D. A refused item remains an ordinary comment; it is not replaced by a more disclosable item. Role expression still requires its own independent license. No role, field, target or successful proof-chain quota exists.

On the same disposable seed, the corrected fixture has 137 shared attempts: 25 lack an eligible known context, 21 encounter G refusal, 52 encounter D refusal and 39 have a license. Separately, 93 relationship-expression invitations yield 36 licenses. Sixteen of the 39 own-fact opportunities have a separate same-speaker role license; only three also draw a role invitation in the same slot. These are **private metadata opportunity counts**, not public clues, inferable target facts or measured advantages. The revised process changes the comment random trajectory, so the before/after counts are not a controlled performance estimate. Parameters are now fixed and will not be tuned to these counts or reader results.

Third-person testimony remains separately identified. A direct statement about C by B on A's page is not rebranded as conditional profile transfer through A–B. Hosting the page does not establish the described person's identity.

## 4. Fixed task and comparison

C2 uses exactly five post-seal targets crossed with the seven declared biography/career fields: birth year, hometown, most recent actual education institution, highest completed education, current residence, current employer and current occupation/status. Anecdotes do not add primary denominator units. Every world and method gets the full source-defined shared domain; hidden person-specific menus are forbidden.

Brier score and log loss are primary proper scores. Truth-assessable target cells are averaged within a field, observed fields equally within a world, and worlds equally. The new named-value goal is separately registered as at least 20 absolute percentage points of recovery improvement, with precision within 2 points of the matched strong comparator. It does not replace or fulfill the old supported-core endpoint.

Recovery is the equal-world mean of correct concrete named emissions divided by all truth-assessable fixed-grid cells. Known-label precision is a pooled ratio. Unknown-label named emissions are reported separately; all-emission precision is unidentified if any exist, with pessimistic/optimistic bounds. Threshold eligibility and a claimed 20-point success require no unknown-label named emissions. Zero emissions have undefined precision, never 100%. Paired bootstrap resamples world clusters and recomputes pooled ratios; paired randomization swaps the two arms within each world.

The shared actual comparator pipeline has three fresh low-reasoning GPT stages: direct probabilities from the complete archive; public observation/joint-scenario extraction; strong refinement from the full archive, initial probabilities and the same extractor output. The residual inherits that final strong output. CPU learned controls receive the same training labels. Extra method LLM stages require matched comparator stages. Equal token/cost claims require actual accounting.

The main method still has to demonstrate value beyond temperature/prior/support-smoothing calibration, exact zero update, untyped aggregation, time-agnostic typed inference and relation-removal controls. Zero update preserves an output exactly; it does not establish nonregression for learned updates. No fitted V9.2 method exists here.

## 5. Complete author input and measured serialization

The final disposable fixture is `private/corpus_v9_2_fixtures/fixture_smoke_v3/`. Its structure has 50 actors, 300 post slots, 750 comment slots, 943 facts, 232 relation episodes, 2,675 knowledge receipts and 835 utterance licenses. It contains zero social-language records.

The retained complete packet is **881,285 bytes**. Its largest content sections are slots (361,738 canonical bytes), licenses (214,232), truth facts (152,509), dated permission buckets (53,916), relations (37,676), contexts (25,712) and schooling episodes (18,416). Thus repeated identifiers and schema syntax were a material context burden.

The exact alternate encoding requires **60 read views, 565,154 bytes and 550,960 Unicode characters**, a **35.87% byte reduction** against the complete canonical packet. The largest view is 10,999 characters; the complete codec manifest is 5,782 characters. Every dictionary/table row, narrative string, context, fact, license and slot is retained, and the written files reconstruct the full packet exactly. The structure hash stayed unchanged when the codec was added.

Tokens were not measured; the active Python environment has no `tiktoken`. These measurements do not establish that an entire author execution, analysis and 1,050 output records fit one effective context. Actual full-read and execution receipts remain necessary. An author may use a private `@S` alias for `record_id`; the expansion command resolves only that metadata field and preserves every text character. Private aliases in prose are rejected, never silently rewritten.

## 6. Verification and exact next steps

`FIXTURE_TESTS_ATTEMPT04.json` records **23 passing tests**. The tests address meaningful failure modes: future knowledge, another person's self knowledge/permission, global restriction bypass, contextual identity, completed-credential fabrication, incompatible work/study, invalid parent/sibling dates, coworker/housemate interval errors, independent role licensing, public metadata leakage, unvisited pages, identity permutation, lossless complete author coverage, escaped codec syntax, identifier-only submission expansion, modified dictionary files and incomplete/changed source/config/seed freezes. A counterfactual fixture clears every D license and applies G everywhere: the original exposure/context-sampling schedule remains unchanged and all refused slots remain present.

The root has reported creating one retained seed per actual allocation and publishing their commitments in `WORLD_SEED_COMMITMENTS.json`. This child did not read the private values. The root review in step 1 below is complete; actual builds and author execution are root-owned follow-on work:

1. Review `SOURCE_REVIEW_MANIFEST.json`, all eleven source hashes, registration, ontology and config; issue the actual root-reviewed freeze receipt referencing all nineteen existing seed commitments.
2. Run `corpus_v92_io.py build-registered` through its guard. It rejects incomplete commitments, changed dependencies, changed ontology/config and any existing actual draw. Preserve logical failures for a versioned code repair; never advance seeds to find preferable worlds.
3. Run genuine fresh authors over the full lossless views. Resolve record aliases if used; then mechanically materialize the original opaque metadata and unchanged authored prose.
4. Run independent full public-only and latent-consistency audits, preserve actual source/execution coverage, and seal the complete language before one-shot target selection.
5. Fit and diagnose methods only within the declared development/selection process; freeze the actual method/comparison before confirmation. Report the entire fixed grid and all required controls.

Example disposable reproduction command, using a new output directory to preserve existing artifacts:

```bash
python src/corpus_v92_io.py fixture \
  --fixture-id fixture_smoke_v92 \
  --seed disposable-fixture-only-20261204-not-a-study-seed \
  --output-dir private/corpus_v9_2_fixtures/new_disposable_reproduction
```

## 7. Rejected and deferred claims

Rejected: unchanged expansion of the invalid old generator; low-GPT-score case selection; hidden gains/entropy acceptance thresholds; relation-based exact copying without evidence; anecdote proliferation; pooled outcomes across revised and legacy regimes; claims that this work already achieved 20 points, authored 1,500 actors, established human realism or became ICML-ready.

Deferred: actual 950-person language and independent audits, fitted learned inference, matched actual GPT results, locked confirmation and claim-appropriate real validation. The existing authorized owner case cannot be presented as a validation of all seven profile fields.

The contribution structure remains C1 typed/time-scoped relationships, C2 relationship-conditioned probabilistic profile inference and C3 dataset plus authorized real validation. A graph wrapper, residual identity formula or synthetic profile simulation alone is insufficient novelty; the existing co-profiling, LLM belief-propagation, evidence-revision and synthetic-profile literature already overlaps those ingredients, as documented in the design review. The learned field/role/time mechanism and its credible controlled evidence still have to supply the research contribution. Model audits do not substitute for a human realism study.
