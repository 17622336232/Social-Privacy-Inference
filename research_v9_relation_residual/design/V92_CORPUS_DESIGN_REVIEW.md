# V9.2 decision: repair the generating assumptions before authoring more worlds

Date: 2026-12-04. Status: **recommended design, not an implemented generator or a completed experiment**.

## Decision

Keep the 11 already authored worlds as a **550-actor legacy cohort**, complete their audits, and preserve every existing prediction and score. Do **not** dispatch new authors for w12–w30 under the unchanged V9.1 generator. Build a separately versioned V9.2 cohort for those 19 still unauthored, 50-actor allocations. This is the feasible way to retain the project’s 1,500-distinct-actor objective without destroying completed work. The eventual release must say **550 legacy actors plus 950 V9.2 actors**, not “1,500 actors generated under V9.2.” Old and revised structures for the same allocation never count as two people.

The revision is warranted by deterministic generation shortcuts and a mismatch between the requested profiling task and anecdote extraction. It is **not** warranted merely because GPT scored well. Existing development predictions have already been seen; the new registration must explicitly say so. Do not copy V9.1’s historical `no_reader_predictions: true` declaration into V9.2. No future structure, seed, target identity or private future label was opened for this review.

This decision does not make the original +20-point goal achieved. It also does not establish ICML novelty. It prevents further expenditure on a population whose construction directly undermines the intended scientific claim.

## 1. What the source code establishes

The following are code properties, not guesses based on five evaluation targets:

| Source behavior | Consequence | Required correction |
|---|---|---|
| `corpus_world.generate_world` assigns all 36 younger actors `attained_education="本科"`. | A correct degree can come from a nearly constant population prior without individual evidence. | Sample distinct, temporally valid education histories; attainment is the highest **completed** credential. |
| Every actor receives the same world-level `current_city`. | City recovery partly tests recognition of the world’s locale, not individual residence. | Separate residence, school and workplace locations; include migration, commuting and remote contacts. |
| Each block of nine younger actor IDs shares exactly one birth year and institution. | Classmate-to-exact-birth-year transfer is a generator rule, not a generally defensible relationship inference. | Vary entry age, entry date, completion and later education within genuine shared school contexts. |
| Actor numbers determine generation, cohort and family membership; handles preserve these numbers. Names also use actor-index formulas. | IDs and naming order can encode answers or relationship structure. A prose instruction not to use IDs does not remove the signal. | Sample latent identities first, independently permute public identifiers, handles, names and identity-list order, and keep the crosswalk private. |
| The current seven family units mostly place same-cohort, same-birth-year children together. | An unintended concentration of same-age siblings strengthens age shortcuts. | Generate sibling age gaps and valid parent-child age gaps before assigning education episodes. |
| Work changes share a fixed transition date, and school duration is universally four years. | Timing can reveal construction regularities rather than actual public temporal evidence. | Sample actor-specific episode dates and program-specific durations, retaining coherent intervals. |
| V9.1 validation requires original actors, facts, relations, contexts and exposure topology to stay unchanged. | More V9.1 opportunity annotations cannot repair the population defects above. | A new generator and version are necessary; this is not another text-only opportunity patch. |

The frozen w04 probability diagnostic is consistent with these concerns: its five targets have one degree value and one residence value. All six wrong highest-probability answers have confidence below 0.5. Therefore “29/35 top choices match latent truth” must not be described as “29 independently evidenced personal facts.” The sample alone would not establish a population-wide defect; the generating code supplies that stronger evidence. See `reports/PROBABILITY_QUERY_CONCENTRATION_W04.json` and `src/corpus_world.py`.

Unchanged V9.1 remains useful as a documented **designed pilot** and a record of negative method findings. Finishing 1,500 under exactly that construction would justify a size statement, but would not repair the evidence for broad social-profile inference.

## 2. Keep the requested research scope exact

V9.2 C2 should have seven fixed fields: birth year, hometown, most recent education institution, highest attained education, residence at the snapshot, employer at the snapshot, and occupation at the snapshot. Clarify “most recent institution” and “completed degree” in the ontology before authoring; attending a school is not graduating from it. Distinguish residence from workplace location and historical occupation from current occupation.

Each target-field pair is one unit. The denominator does not grow when a model writes a longer sentence. Ticket envelopes, lunch containers, untied string, possessions and conversational habits cannot become extra profiling targets. They may remain ordinary social language, and may occasionally be evidence for an allowed attribute, but they do not create an eighth task. An event date is an internal temporal constraint when it helps establish one of these fields.

C1 remains acquaintance and time-scoped relationship episodes. C2 must consume **predicted typed relationship episodes with uncertainty**, not just concatenate sentences about the same actor and rename that relation-conditioned inference. C3 remains the corpus plus separately authorized real validation. The historical one-owner acquaintance diagnostic does not validate the seven-field C2 task on real people.

## 3. V9.2 generator contract

Use a new module, for example `src/corpus_v92_world.py`, with an entry point `generate_world(world_id, private_seed, frozen_config)`. It should build new life histories and then derive contexts, relations, knowledge and exposure. Do not edit old latent facts in place: their dependent knowledge receipts and role intervals would become inconsistent.

The following concrete defaults are a **designed heterogeneous population**, not claims about any real platform. Freeze them before any V9.2 reader. One fixed draw is retained; no world is resampled because its empirical labels, public support or GPT outcomes look easy or difficult.

| Component | Proposed fixed construction |
|---|---|
| Size and language schedule | Retain 50 actors, 300 posts and 750 comments per world. Every actor has a publication opportunity; heavy-tailed activity remains. No minimum number of recoverable facts per target. |
| Public identity | Use an independently seeded random bijection from private actor keys to opaque public IDs. Independently shuffle identity-list order and handles. Draw ordinary names independently of array position. Family surnames can coincide as a natural cue but cannot be a deterministic index code. World names and city vocabularies receive an independent permutation. |
| Adult life histories | Retain a broad younger/older mixture if needed for continuity, but sample actual birth dates and family timing individually. Parent-child age-gap validity and realistic chronology are hard constraints. Siblings can have different ages; school membership is subsequently assigned by compatible history, not actor number. |
| Education | Use multiple completed credentials with an explicit predeclared prior, e.g. 高中 .18, 专科 .25, 本科 .37, 硕士 .16, 博士 .04, conditional on feasible age/history. These are design weights. School attendance may be incomplete and later education may occur. Entry ages vary; do not make all classmates the same birth year or highest degree. Program duration depends on program type. |
| Residence | Draw a world locality regime before histories: local-network or geographically distributed, with probability .5 each. A local regime can use location weights (.70,.15,.10,.05); a distributed regime (.40,.25,.20,.15), over four independently sampled city names. These are design weights, with no rejection of a one-city realization. Add individually timed residence moves; school/work locations do not overwrite residence. |
| Hometown | Draw separately from current residence with a fixed, imperfect locality tendency. Family upbringing may correlate it, but neither siblings, partners nor classmates deterministically share hometown. Preserve the distinction between origin and current residence. |
| Work | Keep diverse employer/occupation options, with variable career changes and dates. Workplace affiliation alone need not establish current formal employment. Explicitly represent current nonemployment/retirement when generated; registry missingness is a separate state. |
| Context and roles | Derive school, work and housing episodes from matching contexts and **actual overlapping intervals**. Former relations remain acquaintance evidence but do not automatically transfer present attributes. Friendships and topical online contact are generated separately. Mixed roles and non-acquainted frequent commenters remain. |
| Disclosure | Separate truth, dated knowledge, speaker-specific willingness, global direct-publication restrictions, and actual public expression as specified below. Do not raise withholding solely to depress GPT’s score. Sample actor-level and field-level disclosure tendencies before targets, then exposure and natural language. Related public facts may support probabilistic inference without authorizing the hidden target value to be directly spoken. |

The weights above should be adopted once or replaced by one documented, source-independent design choice before implementation, not tuned against reader accuracy. Exact empirical diversity thresholds must **not** be used to discard worlds. Instead publish the realized field entropies, within-role agreements and prior-only performance. Structural code assertions may reject logically impossible histories; they must not reject “insufficient desired method advantage.”

### Required temporal and knowledge invariants

1. Every role interval is licensed by its participants’ relevant life histories. Classmates share a schooling context during the stated period, not necessarily a later institution or degree. Coworker employment intersections are explicit; collaboration between different employers needs a distinct relation definition.
2. Education validation is credential-specific. The existing universal `attained_education` age-at-least-20 assertion is unsuitable for high-school credentials and must be replaced.
3. Residence histories have at most one primary residence at a time unless a predefined multi-residence state is used. Employer/occupation multiplicity needs an explicit primary-role rule rather than arbitrary selection.
4. Knowledge starts no earlier than the fact/relationship and relevant contact. Permission remains separate from omniscient author consistency context. Ended facts may be recalled only as historical.
5. A shared-context transfer requires the right subject, context and overlapping interval. An inferred role never licenses arbitrary hobby, hometown, birth-year, present-city or occupation copying.
6. Current missing registry information, a known not-applicable value, outside-vocabulary `OTHER`, low confidence and publicly unobserved information remain different states. Version the ontology/preparer/scorer together if adding a not-applicable category.
7. Exposure precedes comments; replies point to existing earlier records; every acquired account returns its complete history. Hidden context IDs, permission flags, generation routes and source eligibility are never predictor inputs.

### A separate defect: global fact withholding is not target self-withholding

`schedule_publication` and both author-packet exporters filter all speakers' knowledge using the same fact-level `disclosure_policy == "optional"`. Thus a target fact marked `withheld` is removed from **every knowledgeable speaker's direct utterance permissions**. This models a global direct-disclosure restriction, not simply a target who avoids saying it about themselves. V9.1 still permits an alter's separately optional *own* school/employer fact to support an indirect transfer; global withholding therefore does not prove that all relational inference is impossible. It nevertheless suppresses an important natural route in which a target says little while knowledgeable acquaintances independently disclose something relevant.

The new generator should have five distinct layers:

| Layer | Private representation | Meaning |
|---|---|---|
| Truth `H` | Actor, field/value, context and valid interval | What is true in the fictional life history. |
| Knowledge `K` | Knower, fact or relationship, earliest knowledge date, basis | Who could truthfully mention it at this time. Knowledge does not imply publication. |
| Global direct restriction `G` | Fact-level direct-statement restriction, sampled independently of reader results | No character directly states this particular target fact. It is not an information-theoretic guarantee that related public facts reveal nothing. |
| Speaker disclosure tendency `D` | Speaker, owner, field, route, date and opportunity-dependent propensity | A target's own disclosure tendency can differ from a knowledgeable alter's tendency. It also differs from that alter's tendency to talk about their own biography. These are fictional authoring policies, not assertions of real people's consent. |
| Public expression `P` | Actually authored text, with independent source/subject/time annotation | What the reader can observe. A permission or propensity is not already evidence. |

Implement separate `self_disclosure`, `alter_testimony` and `shared_context_self_statement` routes. Retain the old 0.16 global direct-restriction probability as a **declared designed control** if continuity is wanted; do not interpret it as self-privacy behavior or automatically count those facts as unobservable. Sample persistent speaker/field tendencies before any targets or outcomes, for example Beta(2,3) for self expression and Beta(1,4) for alter testimony. These are fixed simulation choices, not empirical platform estimates. They gate otherwise valid opportunities and never supply a minimum clue quota. The shared-context route uses the speaker's own fact permission and a separate dated relationship-utterance license; a target's low self-disclosure propensity cannot automatically disable it.

A route-level utterance license should contain `speaker_id`, `fact_id`, `owner_id`, `route`, `known_since`, permitted historical/current scope and the relevant knowledge receipt. Old `withheld` labels cannot be reinterpreted in place. The V9.2 validator/exporter and the new author contract must use these semantics explicitly.

Four concrete checks are required before language generation:

- If A avoids self-disclosing a school, B knows it, B is eligible to discuss A, and no global direct restriction applies, B may mention A's school. The resulting evidence is **third-party testimony**, not a necessarily relation-mediated inference.
- If directly stating A's school is globally prohibited, B can still independently discuss B's own permitted school and a permitted shared episode. The author must not smuggle A's prohibited fact into B's sentence. A reader may infer a narrower historical association from separately public premises; the independent audit determines its strength.
- If B lacks dated knowledge, neither a high disclosure tendency nor an available relation label permits the utterance. Ended facts remain historical; future knowledge remains unavailable.
- If no relevant public expression results, keep the no-information case. Neither the writer nor the auditor manufactures a successful relational chain to reach a desired method gain.

These distinctions are essential to the mechanism test. Merely letting acquaintances quote more target facts can make a retrieval system stronger while doing little to validate typed conditional inference.

## 4. Create a test of relational information, not an answer-key puzzle

The relevant mechanism is **conditional information**, not forced deductive inheritance of private values. For example, an independently evidenced former-classmate episode and an alter’s dated school history can increase the probability of a target’s historical school association. It cannot by itself prove the target’s most recent institution or exact birth year. A former coworker’s current employer is weak evidence about a target’s current employer after either person changes jobs. These distinctions must have real counterexamples in the population’s ordinary life-history process.

The existing optional third-person and shared-context opportunity mechanisms can be ported after their dependencies are regenerated. They must not select public witnesses by their expected target gain. Record their **realized** public evidence after independent audit, including cases with missing antecedents, unresolved referents, wrong temporal alignment, and no useful target information. Do not delete those cases. If the complete developmental sample contains no useful typed/time-scoped relational information, that is a failed design feasibility finding, not permission to hand-write a successful chain for selected targets.

A separate controlled disclosure study is acceptable: preassign disclosure regimes across actor-field pairs before writing, independently of targets and model predictions. Keep all regimes, including no-information and misleading-surface/valid-alternative-context conditions. Paired versions of one actor count once. Such a study is explicitly controlled, and its rate of relational leakage cannot be reported as platform prevalence or silently pooled with the broad opportunity cohort. If a public view changes, recompute its actual GPT baseline; an old baseline may already contain the removed evidence.

## 5. One implementable learning mechanism

Recommend a **baseline-centered, typed temporal residual model** as the next *research candidate*. It is more coherent than adding unrelated summarizers, but is not yet a novel or successful method.

Let `p*` be actual strong-GPT distributions for the seven fields from the allowed archive. C1 estimates a joint, time-scoped distribution over relation and reference-binding variables `R` from acquired public evidence `E`. C2 learns a correction conditional on those uncertain variables and the actual inherited baseline:

\[
q_\theta(Y,R\mid E,p^*)\propto q_\phi(R\mid E)\prod_{i,k}p^*_{ik}(Y_{ik})\exp\{\lambda F_\theta(Y,R,E,p^*)\}.
\]

At `lambda=0`, the field marginals equal the actual inherited baseline exactly. At nonzero strength, this is a **discriminative correction**; do not claim the GPT prior and extracted evidence are conditionally independent. GPT already read that evidence. The correction must be fitted and evaluated as such.

The displayed density-ratio form assumes positive baseline support. If an actual reader assigns probability zero to a value, multiplication cannot revive that value. Implement an explicit exact-baseline branch at zero update; for nonzero updates, declare a fixed public-prior smoothing rule such as `(1-epsilon)*p* + epsilon*pi_public`, with `epsilon` frozen using development/selection only. Give the same smoothing/calibration option to the learned control and disclose it. Do not conceal this numerical/support change inside a theorem of exact identity.

`F` should have field- and role-specific terms conditioned on temporal overlap, source/identity uncertainty, and public provenance. Same-school equality is relevant to the matching schooling episode; it is not a universal preference for equal attributes. A shared source or reused premise is represented once in the structured factors, and its multiple downstream consequences remain linked. Attribute candidates must cover the declared ontology or explicitly retain omitted mass; never expose private per-person candidate menus.

Fit on development worlds with proper predictive loss, baseline-distance regularization, and C1 relation supervision. The C2 training inputs use **out-of-world C1 predictions**, not gold relationships masquerading as inferred edges. Include the exact zero-update model and train-only probability calibration controls. Use simple low-dimensional compatibility functions first; complexity must be justified by a reproducible error, not by an ICML-sounding name. No theorem of nonregression follows from having a zero member or a KL penalty.

The versioned output ledger retains unchanged baseline entries and makes only seven-field additions/corrections. An uncertain probability update is not automatically a definite assertion. Definite assertion thresholds and contradiction policies are calibrated separately and frozen. A predictor that only adds anecdotes, uses `relation_id=null` for all improvements, or performs equally after typed relations are removed does not substantiate C2.

Budgeted acquisition is a later C1 extension: choose visible linked accounts using predicted value of public evidence, with possible two-page complementarity. It may use only current acquired evidence and learned outcome models. Do not add this large subsystem before the core typed temporal correction has measurable signal; the existing known-witness oracle is not a learned policy result.

## 6. Prospective split and endpoint decisions

**Use a new experiment registration.** The old V9 study remains a development study with its frozen core endpoint and negative findings; its originally planned confirmation is not completed under the original generating regime. Do not retroactively relabel new results as that old confirmation.

| Allocation | Role in the new study | Actors |
|---|---|---:|
| w01–w11, existing versions | Legacy construction, audit and historical/development results; no pooled V9.2 primary estimate | 550 |
| V9.2 w12–w16 | New-regime development and training | 250 |
| V9.2 w17–w19 | One-use model/policy selection and calibration | 150 |
| V9.2 w20–w30 | Untouched confirmation after complete method freeze | 550 |

This reallocates *unexecuted* old selection/confirmation allocations before V9.2 language or readers. Document the transition explicitly. Preserve the original target-seed commitment, apply a declared version-specific binding to the exact audited archive and private/public identity crosswalk, and select five targets uniformly after sealing. No old target identity is reused as a requirement. Five development worlds and three selection worlds are limited; they do not support a narrow distribution-free two-point safety certification.

Recommended V9.2 profile evaluation:

- **Primary probabilistic endpoint:** equal-world, equal-field multiclass Brier loss on the fixed seven-field grid, with log loss as a prespecified companion. All truth-assessable cells stay in the denominator; missing registry labels remain explicitly unscored. Analyze independently audited direct-evidence, relational-evidence, weak-association and no-public-evidence strata without selecting the test set by those outcomes.
- **Plain-language recovery endpoint:** exact named-value predictions and the number correct out of the full fixed grid. For abstaining systems, report correct emitted values divided by the full grid, emitted-value precision, coverage and errors per target at frozen thresholds. `OTHER`/not-applicable accuracy is separate from recovery of a named personal value.
- **Grounding endpoint:** independently audited adequacy of citations and strength of definite assertions. This is distinct from a probabilistic guess matching latent truth. A hidden true value is not automatically a recoverable fact or an unsupported model’s semantic “miss.”
- **Original V9 endpoint:** preserve its archived results and definition. The new fixed-field endpoint is not the old free-form confirmed-core denominator, and a new gain cannot satisfy the old +20-point claim retroactively.

The requested +20 absolute-point target may be retained as an explicitly **new prospective target on named-value recovery at comparable precision**. It must be reported alongside proper losses and the exact thresholds/denominator, never achieved by relabeling Brier improvement as percentage points. Do not select the new corpus, omit easy fields, weaken GPT or repeatedly examine confirmation until the number appears. If +20 is infeasible or unsupported, report that result.

## 7. Strong controls and the actual novelty test

Both arms inherit the same actual strong-GPT output and receive the same public archive/domain information and additional reading opportunity. Report configured stages, actual bytes/time, failures and unavailable token usage. Evaluate: strong direct GPT refinement; train-only marginal/temperature calibration; untyped graph aggregation; typed but time-agnostic correction; full typed temporal correction; removal of inferred relationships; and an oracle-role diagnostic explicitly excluded from achieved performance. Training supervision must be disclosed and available to learned comparator adaptations.

The decisive questions are whether typed temporal relations add conditional information beyond the strong GPT baseline, whether the learner uses that information on held-out worlds, and whether its calibration survives changed marginal distributions. Useful diagnostics include identifier-permutation invariance, renaming/relabeling of public values, and role/temporal ablations. These cannot be presented as extra independent people or worlds.

There is substantial prior art:

- [Li, Wang and Chang, WWW 2014](https://archives.iw3c2.org/www2014/proceedings/proceedings/p819.pdf) already jointly infer attributes and relationship types and propagate attributes through appropriate relationship types. “Friends have different roles, therefore jointly optimize roles and profiles” is not a new core idea.
- [Wang et al., ICML 2025, LLM-BP](https://proceedings.mlr.press/v267/wang25bq.html) combine LLM-based task-adaptive attribute representations with belief propagation and adaptable graph aggregation. Adding an LLM to a factor graph is insufficient novelty.
- [Gao et al., ACL 2023, RARR](https://aclanthology.org/2023.acl-long.910/) research and revise generated text while preserving original content. A baseline-preserving edit ledger alone is not new.
- [Li et al., ICML 2025, EgoPrivacy](https://proceedings.mlr.press/v267/li25ds.html) couple a multi-task privacy benchmark with a retrieval-augmented attack and comparisons under stated threat models. The relevant standard is a concrete attack mechanism and evidence, not its paragraph template alone.

Accordingly, the remaining plausible research distinction is a rigorously evaluated method for **baseline-relative corrections under uncertain, time-scoped relationship and provenance dependencies**, possibly coupled later to constrained discovery. That is a hypothesis to test. Without a technically new estimator/objective/inference property, an indispensable mechanism ablation and convincing real/held-out evidence, the candidate is still an integration of known ideas. A more difficult synthetic generator cannot supply missing method novelty.

## 8. Exact next implementation sequence

1. Preserve original protocol and all existing structures; write `design/v9_2/STUDY_REGISTRATION.json` with the split, fields, metrics, model/comparison budgets, known legacy findings and prohibited outcome-conditioned selection. Record that V9.2 is recommended now and implemented only after source/config hashes are fixed.
2. Implement the isolated life-history generator, public-identity remapping and new structural validator. Use only disposable synthetic fixture seeds for mechanical checks. Do not inspect future private world labels to tune parameters.
3. Add a generator-level information audit: degree/residence distributions, within-role agreement by field/time, sibling/cohort age variation, public-ID independence by construction, and invariant checks. Publish aggregate diagnostics; do not accept/reject worlds on reader scores or empirical ease.
4. Freeze config and source hashes; derive private version-specific world seeds once. Generate w12–w30 into `private/corpus_v9_2/`, preserving all old directories. Produce fresh author packets and rebuild every dependent role, receipt, exposure and schedule rather than copying stale V9.1 dependencies.
5. Author and independently audit w12 first with no selected targets or model predictions. Fix actual logic/permission defects through retained revisions. Any generator redesign becomes a new prospective version; no selective successful-case repair. Then author the remaining committed worlds.
6. Freeze the seven-field public ontology and evaluation semantics; adapt the existing probability preparation/scoring code and keep original scorers unchanged. Prohibit anecdote candidates in the new C2 response schema.
7. Run actual shared-strong GPT, C1 and residual readers on V9.2 development worlds; train the low-dimensional typed temporal residual using out-of-world inferred relations. Complete strong controls and provenance/risk tests before one-use selection and locked confirmation.
8. Finish corpus audits/counting and update the paper only with implemented mechanisms and measured results. C3 real-world profiling validation remains uncompleted unless separately authorized matching evidence exists. Official ICML formatting, 1,500 authored identities and a prospective +20 target are not submission-readiness certificates.

## Accepted, rejected and deferred

**Accept:** a 950-actor separately versioned prospective cohort; honest composite 1,500-actor counting; new fixed seven-field task; proper uncertainty scoring; actual strong-GPT inheritance; learned typed temporal correction as a candidate; provenance and nonregression caveats.

**Reject:** continuing unchanged V9.1 as a cure for its structural shortcuts; backdating a no-reader declaration; pooling changed regimes into one confirmation score; converting anecdotes into profiling gains; deterministic classmate age/degree copying; modifying samples to force +20; treating a graph/residual wrapper as established novelty.

**Defer:** a second complete new 1,500-actor homogeneous cohort, expensive acquisition-policy machinery, broad theoretical nonregression guarantees, and claims of ICML-ready novelty or full real-world validation. These require additional evidence or resources; they are not prerequisites for the immediate corrected 19-world implementation.
