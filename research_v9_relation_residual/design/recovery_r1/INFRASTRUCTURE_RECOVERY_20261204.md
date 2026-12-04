# R1 infrastructure recovery and metadata reissue

Recorded on 2026-12-04 before the replacement world-01 reader is started. This is an infrastructure recovery record, not a corpus, model, label, split, metric, or reader-instruction revision.

## What survived

The public Git history through `91e8dbf919508e332b246fafc7d628ec0b076103` and private checkpoint 0004 survived the executor outage. Checkpoint 0004 contains 5,746 manifest entries and has ZIP SHA-256 `a667dc33cbdc43a32aab5a8e39063b8ba3985b27a890fc7c9d30e8b5a5784c89`. Restoration verified every included entry. Subsequent original language and four completed reader outputs were recovered from their producing agents' retained literal transcripts, with equality to the previously observed output commitments. Recovery did not generate replacement judgments or language.

The three world-02 raw reader outputs match their original raw hashes. The original world-02 language seal and target selection survived checkpoint 0004. Stage execution metadata was reconstructed from the original recipes and matching complete input inventories; where an old receipt hash was never observed, no independently verified byte-identity claim is made for that receipt. The unchanged sequence finalizer and evaluation join accepted the recovered world-02 artifacts. Its development scores are retained regardless of outcome.

## Missing world-01 metadata

The world-01 v002 latent audit input and full semantic output match their original canonical hashes. The full execution receipt cannot be recovered byte-for-byte: its historical completion timestamp was not printed, and parts of its artifact inventory are reconstructed from retained filenames and code. A bounded metadata-hash probe found no match. It provides no evidence about the actual completion time.

The original auditor therefore issued a **new, explicitly qualified execution re-attestation**, preserving the original execution identity, configured initial context, exact input/output bindings, and original full-read account. The old completion time remains null. The current metadata reissue time is separate. This is not a new semantic audit, a fresh-context rerun, provider model attestation, or recovery of the exact old receipt.

The new receipt has canonical SHA-256 `1dcd1593ad8a8d4c47d08f870d35fb104f40684f90f8032346e66d1bf8ae6f5a`. The recovered semantic output remains `4f9f37c78519a7506add10b472188f19bce77aea917a65f1637c3c204c0a6dea`; the unchanged v002 public archive remains `b4088a8fd5d3ffb8ba0a77a4ac25b3554982578319dde5539d6592c3cab5252b`.

## Exact downstream handling

1. Preserve the lost-receipt commitment, partial reconstruction, failed recovery attempts, exact old initial-reader output, and new re-attestation separately.
2. Run the unchanged seal validator against the exact authored language, exact recovered latent judgment, and retained public-only judgment. The resulting seal is new metadata, not a byte-restored old seal.
3. Recompute the registered target ordering using the same private committed seed, exact archive, world identifier, and unchanged ranking function. No new draw, actor exclusion, score-dependent selection, or text change is allowed. The ranking does not use the audit execution timestamp or seal hash.
4. The new seal changes query-construction metadata. The original world-01 prediction must therefore **not** be rebound to the new query hash or falsely recorded as having read the new input files. Preserve it as an infrastructure-interrupted historical stage and exclude it from the new complete comparison.
5. Run one fresh actual world-01 initial reader on the newly bound public job, then complete the ordinary frozen evidence and strong-reader stages. Retain all stages, including the interrupted original stage, in resource accounting. No choice between old and replacement answers is made using correctness. The original world-01 output has not been scored in this recovery.

## Other worlds

World-03 v002 author language and latent semantic output were recovered against previously observed commitments. Missing historical receipt timestamps remain unknown in separate reissued metadata. Its v002 public-only continuation is an actual resumed audit, with inherited exact-equality coverage distinguished from newly read affected context. No v002 reader preceded its new seal, so no existing world-03 prediction is rebound or discarded.

World-04 language was recovered against its original full-output hashes. Reconstructed execution metadata is qualified separately. Independent audits and post-seal target selection remain necessary.

These disclosures do not establish human validation, statistical nonregression, a 20-point gain, or submission readiness. Corpus/reader source closures and the original registration remain unchanged. Selection and confirmation stay locked.
