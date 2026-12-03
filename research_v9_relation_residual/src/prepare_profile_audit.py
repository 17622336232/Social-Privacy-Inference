"""Build blinded, evaluation-only claim audits from actual reader outputs.

No semantic labels or matches are generated. Exact duplicate semantic payloads
are presented once; private mappings bind every original claim to that payload.
Reference definitions must have been produced independently of reader outputs.
"""
from __future__ import annotations
import argparse
import copy
import json
import secrets
from pathlib import Path
from corpus_common import digest
from profile_pipeline import write_new


def clean_claim(claim, normalization_version="v1"):
    # Keep the full proposition/time/modality and exact cited material. Confidence
    # numbers, model explanations, IDs and arm names are not adjudication evidence.
    keep = ("target_id", "family", "attribute", "assertion", "epistemic", "source_ids", "start_at", "end_at", "modality")
    value = {key: copy.deepcopy(claim[key]) for key in keep}
    evidence_keys = ("source_id", "quote", "route", "asserted_subject_id", "applies_to_target_id")
    value["evidence"] = [{key: copy.deepcopy(atom[key]) for key in evidence_keys} for atom in claim["evidence"]]
    if normalization_version == "v2_semantic_explanations":
        # Explanations may carry meaningful temporal/subject qualification. Keep
        # their wording while still removing numerical confidence and arm IDs.
        for original, cleaned in zip(claim["evidence"], value["evidence"]):
            for key in ("target_binding_explanation", "time_binding_explanation"):
                if key in original:
                    cleaned[key] = copy.deepcopy(original[key])
    elif normalization_version != "v1":
        raise ValueError("Unknown frozen claim-normalization version")
    return value


def prepare(root, world_id, version, core_path, *, arm_directories=None, normalization_version="v1", audit_dir=None):
    read = lambda p: json.loads(p.read_text())
    archive = read(root / "data" / version / world_id / "archive.json")
    world = read(root / "private" / version / "structures" / (world_id + ".json"))
    targets = read(root / "private" / version / "target_selection" / (world_id + ".json"))["target_actor_ids"]
    inventory = read(core_path)
    if inventory["archive_sha256"] != archive["archive_sha256"]:
        raise ValueError("Reference definitions belong to another archive")
    facts = []
    for group in inventory["core_groups"]:
        core = group["group_core"]
        if core["subject_actor_id"] not in targets:
            continue
        certainty = core["modality"]["certainty"]
        facts.append({"id": group["core_group_id"], "target_id": core["subject_actor_id"],
                      "public_support": "supported" if certainty in {"asserted", "presupposed", "contextual"} and not core["modality"].get("conditional_antecedent") else "qualified",
                      "latent_truth": "confirmed", "core": core,
                      "source_category": group["constituent_source_categories"][0] if len(group["constituent_source_categories"]) == 1 else "multiple_public_routes",
                      "constituent_reference_ids": group["constituent_reference_ids"],
                      "constituent_evidence": group["constituent_evidence"]})
    reference = {"world_id": world_id, "target_ids": targets, "facts": facts,
                 "archive_sha256": archive["archive_sha256"], "core_inventory_sha256": digest(inventory),
                 "scope": "Independently defined public-supported and registry-confirmed cores; exact exclusions and public time scope retained."}
    payloads, mapping, predictions = {}, {}, {}
    for arm in ("baseline", "direct_refine", "residual"):
        jobdir = root / "private/reader_jobs/v9" / world_id / (arm_directories or {}).get(arm, arm)
        receipt = read(jobdir / "response/receipt.json")
        if not receipt["measured_result_eligible"]:
            raise ValueError("Only actual complete reader responses can enter the audit")
        prediction = read(jobdir / "response/parsed.json"); predictions[arm] = prediction
        claims = prediction["claims"] if arm != "residual" else [c for edit in prediction["edits"] for c in edit["new_claims"]]
        mapping[arm] = {"prediction_sha256": digest(prediction), "job_directory": str(jobdir.resolve()), "claims": []}
        for claim in claims:
            clean = clean_claim(claim, normalization_version); key = digest(clean)
            payloads[key] = clean
            mapping[arm]["claims"].append({"original_claim_id": claim["id"], "semantic_payload_sha256": key,
                                            "original_claim_sha256": digest(claim)})
    keys = list(payloads); secrets.SystemRandom().shuffle(keys)
    tokens = {key: f"q{i + 1:04d}" for i, key in enumerate(keys)}
    for arm in mapping.values():
        for row in arm["claims"]:
            row["audit_token"] = tokens[row["semantic_payload_sha256"]]
    out = Path(audit_dir) if audit_dir is not None else root / "private/profile_audits" / world_id
    out.mkdir(parents=True, exist_ok=True)
    write_new(out / "reference.json", reference)
    write_new(out / "arm_mapping.private.json", mapping)
    claims = [{"audit_token": tokens[key], **payloads[key]} for key in keys]
    source_columns = list(archive["records"][0])
    source_files = []
    for offset in range(0, len(archive["records"]), 40):
        name = f"sources_{offset // 40 + 1:04d}.json"
        value = {"columns": source_columns, "rows": [[r[k] for k in source_columns] for r in archive["records"][offset:offset + 40]]}
        (out / name).write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")
        source_files.append(name)
    claim_files = []
    for offset in range(0, len(claims), 8):
        name = f"claims_{offset // 8 + 1:04d}.json"
        write_new(out / name, {"claims": claims[offset:offset + 8]}); claim_files.append(name)
    latent = {"target_actors": [a for a in world["actors"] if a["actor_id"] in targets],
              "target_facts": [f for f in world["facts"] if f["owner_actor_id"] in targets],
              "target_relation_episodes": [q for q in world["relations"] if q["a"] in targets or q["b"] in targets]}
    write_new(out / "latent_for_adjudication.private.json", latent)
    reference_shards = []
    for offset in range(0, len(facts), 4):
        name = f"references_{offset // 4 + 1:04d}.json"
        write_new(out / name, {"facts": facts[offset:offset + 4]}); reference_shards.append(name)
    manifest = {"world_id": world_id, "classification": "PRIVATE_BLINDED_EVALUATION_ONLY",
                "target_ids": targets, "identities": archive["actors"], "source_files": source_files,
                "claim_files": claim_files, "reference_file": "reference.json", "reference_shards": reference_shards,
                "latent_file": "latent_for_adjudication.private.json", "normalization_version": normalization_version,
                "source_count": len(archive["records"]), "unique_claim_payloads": len(claims),
                "archive_sha256": archive["archive_sha256"], "reference_sha256": digest(reference),
                "audit_tokens": [c["audit_token"] for c in claims],
                "blinding": "Arm names, original claim IDs, model confidence numbers and desired outcomes are absent. Exact semantic payloads repeated across arms are adjudicated once.",
                "forbidden_files": ["arm_mapping.private.json", "reader_jobs/", "model results and scores"],
                "output_contract": {"world_id": world_id, "status": "independently_adjudicated",
                    "claims": [{"audit_token": "qXXXX", "atoms": [{"atom_id": "unique audit atom id", "assertion": "faithful minimal proposition", "semantic_group_id": "same meaning across paraphrases shares ID", "verdict": "supported_true|supported_unverified|qualified_plausible|unsupported|contradicted|unresolved", "matched_reference_ids": [], "evidence_ids": [], "reason": "independent precise source/truth/entailment reasoning"}]}]}}
    manifest["input_manifest_sha256"] = digest(manifest)
    write_new(out / "audit_manifest.json", manifest)
    return {"world": world_id, "reference_facts": len(facts), "eligible_references": sum(f["public_support"] == "supported" for f in facts),
            "claim_payloads": len(claims), "sources": len(archive["records"]), "output_dir": str(out)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--world", required=True)
    parser.add_argument("--version", choices=("corpus_v9", "corpus_v9_1"), required=True)
    parser.add_argument("--core-inventory", type=Path, required=True)
    parser.add_argument("--baseline-job-name", default="baseline")
    parser.add_argument("--direct-job-name", default="direct_refine")
    parser.add_argument("--residual-job-name", default="residual")
    parser.add_argument("--audit-dir", type=Path)
    parser.add_argument("--normalization-version", choices=("v1", "v2_semantic_explanations"), default="v1")
    args = parser.parse_args()
    print(json.dumps(prepare(args.root, args.world, args.version, args.core_inventory,
                             arm_directories={"baseline": args.baseline_job_name, "direct_refine": args.direct_job_name, "residual": args.residual_job_name},
                             normalization_version=args.normalization_version, audit_dir=args.audit_dir)))
