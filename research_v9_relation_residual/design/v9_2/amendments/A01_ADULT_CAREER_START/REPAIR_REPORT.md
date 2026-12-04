# A01: actual-adulthood career chronology repair

**Ready for root review. No actual retry has been performed by the child.**

The original frozen generator's first retained actual w12 draw produced two `Employment starts before adult history` errors. Minimum authorized inspection found three first jobs before the actual eighteenth birthday: two caught by the year-only comparison, and one hidden within the same calendar year. The starts were 67, 197 and 358 days early. All three followed early completed high school, rather than tertiary dropout. The broader same-function boundary also affects an early dropout, so the targeted fixture covers both routes.

## Repair and preserved scope

The generator consumes the same school-end-plus-delay random draw, then sets:

`career_start = max(school_end + sampled_delay, actual_eighteenth_birthday)`.

The validator now compares exact dates instead of subtracting birth years. New private structures carry `generation_logic_revision = A01_ADULT_CAREER_START`. No validation criterion was weakened. No population, disclosure, exposure, ontology, split, endpoint or comparison parameter changed.

The original eleven source/dependency files, tests, config, ontology, registration, source freeze and public seed commitments are preserved under `prior_source/` and `prior_design/`. The original failed draw remains unchanged at `private/corpus_v9_2/failed_builds/w12.json`, SHA256:

`2fffa06c7a28eec341887356f2c26f6c91a55036d8fb110f7d7bb594b7175950`.

The same retained seed must be used. A career-date correction can alter downstream seeded histories, contexts, licenses and schedules; the amendment explicitly does not claim that every other generated value is unchanged. The repair is not a seed redraw, case selection or response to a model score. No language, target, reader, fitted model or performance result existed for w12 when the logical error was diagnosed.

## Executable retry guard

Only three production files change: `corpus_v92_world.py`, `corpus_v92_validate.py` and `corpus_v92_io.py`. `SOURCE_CHANGES.diff` includes their exact diff and the focused test additions. `A01_SOURCE_REVIEW_MANIFEST.json` contains every current source hash.

`retry-logical-build` requires all of the following before reserving an attempt:

- A newly accepted current source/config freeze, with unchanged config/ontology and all nineteen retained seed commitments.
- A separate root review with status `ROOT_REVIEWED_LOGICAL_REPAIR_SAME_RETAINED_SEED`, amendment ID `A01_ADULT_CAREER_START` and allocation `w12`.
- Exact hashes binding the preserved original freeze, original failed build, current amendment registration and current freeze.
- The provided seed's hash matching both the original failed world and the current retained commitment.
- Zero original language, no original targets and only the reviewed adult-career error class.
- A declared one-attempt limit and no existing actual structure/author packet.

The API creates an exclusive attempt receipt before generation. It never deletes or overwrites the original failure. If the retry fails or crashes, the reservation remains and blocks a second unreviewed retry. A failed retried world receives its own artifact. The ordinary `build-registered` path continues rejecting w12 while its original failure exists; only the explicit reviewed repair path may proceed.

The root should copy/fill `REPAIR_REVIEW_TEMPLATE.json`, including the canonical digest of the newly accepted freeze, then invoke the new command using the existing w12 seed file. The child neither read that seed nor invoked this actual retry. Future w13–w30 builds use the amended accepted source freeze and their unchanged retained seeds through ordinary `build-registered`.

## Verification

`FIXTURE_TESTS_A01_ATTEMPT01.json` records **26 passing tests**. New tests check an early completed-secondary route and an early-tertiary-dropout route against an exact birthday; reject a pre-birthday job that passes a year-only age check; and exercise the same-seed/hash/allocation/one-attempt retry guard. In the retry-guard fixture, actual generation is mocked and stops before any real world is created. The test confirms that the original failure remains byte-identical and that a second attempt is refused.

The updated executable disposable fixture is `private/corpus_v9_2_fixtures/fixture_smoke_v4_A01/`. It passes validation and complete written-dictionary reconstruction. It has zero language records. The full retained author packet is 881,285 bytes; the lossless dictionary view remains 565,154 bytes. Neither this fixture nor its descriptive metadata is an acceptance criterion for actual worlds.

Current review identities:

| Artifact | SHA256 |
|---|---|
| Amended study registration | `021f7e005b31243f2a2e9ea4472de8b378ff3a8d59d64e9a7f6a6a042e643524` |
| A01 amendment registration | `76e27ac09e31d3a166e6ee8a065939d578d4d5ca67687aad784d68bb614afc0c` |
| Original accepted source freeze | `bfa070d43de68c860aec257b7ce17a5ca42df52c03070553b9a1989480627178` |
| Unchanged public nineteen-seed commitments | `e6a2ec168cc7edf3b998522b7c2fbb4657a943253df74df52abe2a490d0600b8` |

The amendment is a prospective logical repair after one failed structural draw. It supplies no method result, corpus-completion claim or ICML novelty claim.
