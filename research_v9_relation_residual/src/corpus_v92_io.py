"""V9.2 fixture/build, authoring, public projection and independent-audit APIs.

Actual study worlds require a root-reviewed source/config/seed commitment.
This module never generates language, model predictions or semantic judgments.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import re
from pathlib import Path

from corpus_common import digest, read_json, read_jsonl, write_json, write_jsonl
from corpus_materialize import public_projection, validate_public_archive, make_language_seal
from corpus_targets import select_targets
from corpus_v92_config import VERSION, SCHEMA, FIELDS, DEFAULT_CONFIG, public_ontology
from corpus_v92_world import generate_world
from corpus_v92_validate import validate_world, information_audit
from corpus_v92_authoring import export_writer_packet, CONTRACT
from corpus_v92_codec import expand_submission

REGISTERED_ALLOCATIONS = {f"w{i:02d}" for i in range(12,31)}
LOGICAL_REPAIR_ID = "A01_ADULT_CAREER_START"
PRODUCTION_SOURCES = ["src/corpus_v92_config.py", "src/corpus_v92_world.py", "src/corpus_v92_validate.py",
                      "src/corpus_v92_authoring.py", "src/corpus_v92_io.py", "src/corpus_v92_codec.py"]


def require_v92(world):
    if world.get("schema_version") != SCHEMA or world.get("corpus_version") != VERSION:
        raise ValueError("Expected isolated V9.2 structure")
    report = validate_world(world)
    if report["status"] != "passed":
        raise ValueError("Invalid V9.2 structure: " + "; ".join(report["errors"][:8]))


def source_hashes(root):
    """Hash every local Python dependency, including imported legacy constants.

    Parse imports statically; do not execute modules or open data/seed files.
    The receipt fails closed if a dependency later changes or is added.
    """
    root = Path(root)
    pending,seen = list(PRODUCTION_SOURCES),set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        tree = ast.parse((root/name).read_text())
        for node in ast.walk(tree):
            modules = ([node.module] if isinstance(node,ast.ImportFrom) and node.module else
                       [alias.name for alias in node.names] if isinstance(node,ast.Import) else [])
            for module in modules:
                candidate = "src/"+module.split(".")[0]+".py"
                if (root/candidate).is_file() and candidate not in seen:
                    pending.append(candidate)
    return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in sorted(seen)}


def validate_freeze(root, freeze, allocation, private_seed):
    root = Path(root)
    if allocation not in REGISTERED_ALLOCATIONS:
        raise ValueError("Actual V9.2 allocation must be w12-w30")
    if freeze.get("status") != "ROOT_REVIEWED_SOURCE_AND_CONFIG_FREEZE":
        raise ValueError("Actual worlds await explicit root review and source/config freeze")
    if freeze.get("config_sha256") != digest(DEFAULT_CONFIG) or freeze.get("source_raw_sha256") != source_hashes(root):
        raise ValueError("Current source/config differs from the root-reviewed freeze")
    registration = root/"design/v9_2/STUDY_REGISTRATION.json"
    if freeze.get("registration_raw_sha256") != hashlib.sha256(registration.read_bytes()).hexdigest():
        raise ValueError("Study registration changed after freeze")
    registered=read_json(registration)
    for filename,expected,section,prefix in (
            ("FROZEN_DESIGNED_CONFIG.json",DEFAULT_CONFIG,"generation","config"),
            ("PUBLIC_ATTRIBUTE_ONTOLOGY.json",public_ontology(),"profile_task","ontology")):
        path=registration.parent/filename
        if read_json(path)!=expected or registered[section].get(prefix+"_canonical_sha256")!=digest(expected) or registered[section].get(prefix+"_raw_sha256")!=hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError("Published configuration/ontology differs from registered source semantics")
    commitments=freeze.get("world_seed_commitments",{})
    if set(commitments)!=REGISTERED_ALLOCATIONS or not all(isinstance(v,str) and re.fullmatch(r"[0-9a-f]{64}",v) for v in commitments.values()):
        raise ValueError("Commit all nineteen world seeds before the first actual generation")
    if commitments.get(allocation) != hashlib.sha256(str(private_seed).encode()).hexdigest():
        raise ValueError("World seed lacks its prospectively frozen commitment")


def build_registered_world(root, allocation, private_seed, freeze):
    """Runner-owned actual generation, intentionally unavailable before review."""
    root = Path(root); validate_freeze(root,freeze,allocation,private_seed)
    directory = root/"private/corpus_v9_2"
    structure = directory/"structures"/(allocation+".json")
    if structure.exists() or (directory/"authoring"/allocation).exists() or (directory/"failed_builds"/(allocation+".json")).exists():
        raise FileExistsError("Refusing to overwrite/re-draw a registered actual world")
    world = generate_world(allocation,private_seed)
    validation = validate_world(world)
    if validation["status"] != "passed":
        # Preserve the failed draw. Do not advance a seed until a nicer world appears.
        write_json(directory/"failed_builds"/(allocation+".json"),{"world":world,"validation":validation},private=True)
        raise ValueError("Logical generation failure preserved; requires a versioned code repair, never outcome-based seed resampling")
    write_json(structure,world,private=True)
    writer = export_writer_packet(world,directory/"authoring"/allocation)
    write_json(directory/"validation"/(allocation+".json"),validation,private=True)
    write_json(directory/"information_audits"/(allocation+".json"),information_audit(world),private=True)
    receipt = {"status":"registered_private_structure_and_author_packet_no_language",
               "allocation_id":allocation,"public_world_id":world["world_id"],"structure_sha256":world["structure_sha256"],
               "writer_packet_sha256":writer["packet_sha256"],"freeze_sha256":digest(freeze),
               "registered_actors":50,"actual_language_actors":0,"actual_language_records":0}
    write_json(directory/"build_receipts"/(allocation+".json"),receipt,private=True)
    return receipt


def validate_logical_repair(root,allocation,private_seed,freeze,repair):
    """Authorize one reviewed same-seed retry while retaining the failed draw."""
    root=Path(root)
    validate_freeze(root,freeze,allocation,private_seed)
    if repair.get("status")!="ROOT_REVIEWED_LOGICAL_REPAIR_SAME_RETAINED_SEED" or repair.get("amendment_id")!=LOGICAL_REPAIR_ID or repair.get("allocation_id")!=allocation or allocation!="w12":
        raise ValueError("No root-reviewed A01 same-seed repair authorization for this allocation")
    if repair.get("reviewed_current_freeze_sha256")!=digest(freeze):
        raise ValueError("Logical repair does not bind the reviewed current freeze")
    amendment=root/"design/v9_2/amendments"/LOGICAL_REPAIR_ID/"AMENDMENT_REGISTRATION.json"
    if repair.get("amendment_registration_raw_sha256")!=hashlib.sha256(amendment.read_bytes()).hexdigest():
        raise ValueError("Logical repair amendment changed after root review")
    prior_path=root/"design/v9_2/amendments"/LOGICAL_REPAIR_ID/"prior_design/ROOT_SOURCE_CONFIG_FREEZE.json"
    if repair.get("prior_freeze_raw_sha256")!=hashlib.sha256(prior_path.read_bytes()).hexdigest():
        raise ValueError("Preserved original source freeze does not match repair review")
    prior=read_json(prior_path)
    if prior.get("status")!="ROOT_REVIEWED_SOURCE_AND_CONFIG_FREEZE":
        raise ValueError("The preserved prior receipt was not an accepted source/config freeze")
    if prior.get("world_seed_commitments")!=freeze.get("world_seed_commitments"):
        raise ValueError("Logical repair may not change any of the nineteen retained seed commitments")
    failure=root/"private/corpus_v9_2/failed_builds"/(allocation+".json")
    if repair.get("failed_build_raw_sha256")!=hashlib.sha256(failure.read_bytes()).hexdigest():
        raise ValueError("Original failed draw changed or is not the reviewed failed draw")
    failed=read_json(failure);world=failed["world"]
    if (world.get("allocation_id_private")!=allocation or world.get("private_seed_commitment_sha256")!=hashlib.sha256(str(private_seed).encode()).hexdigest()
            or world.get("language_records_generated")!=0 or world.get("targets") is not None):
        raise ValueError("Logical retry must use the same retained unexposed seed and zero-language draw")
    if failed["validation"].get("status")!="failed" or not failed["validation"].get("errors") or set(failed["validation"]["errors"])!={"Employment starts before adult history"}:
        raise ValueError("A01 repair is restricted to the reviewed adult-career chronology failure")
    if repair.get("retry_limit_per_allocation")!=1 or repair.get("same_seed_commitments_required") is not True:
        raise ValueError("Logical repair must declare exactly one same-seed retry")
    return failure


def retry_logical_build(root,allocation,private_seed,freeze,repair):
    """Root-owned API. Never deletes or overwrites the original failed artifact."""
    root=Path(root);failure=validate_logical_repair(root,allocation,private_seed,freeze,repair)
    directory=root/"private/corpus_v9_2"
    structure=directory/"structures"/(allocation+".json")
    authoring=directory/"authoring"/allocation
    if structure.exists() or authoring.exists():raise FileExistsError("An actual structure/author packet already exists")
    attempt=directory/"logical_repair_attempts"/LOGICAL_REPAIR_ID/(allocation+".json")
    attempt.parent.mkdir(parents=True,exist_ok=True)
    attempt_receipt={"status":"one_reviewed_same_seed_retry_reserved","amendment_id":LOGICAL_REPAIR_ID,
        "allocation_id":allocation,"failed_build_raw_sha256":hashlib.sha256(failure.read_bytes()).hexdigest(),
        "retained_seed_commitment_sha256":hashlib.sha256(str(private_seed).encode()).hexdigest(),
        "current_freeze_sha256":digest(freeze),"root_repair_review_sha256":digest(repair)}
    # An exclusive reservation is kept even if generation raises unexpectedly.
    with attempt.open("x") as handle:
        __import__("json").dump(attempt_receipt,handle,ensure_ascii=False,indent=2);handle.write("\n")
    attempt.chmod(0o600)
    world=generate_world(allocation,private_seed)
    validation=validate_world(world)
    if validation["status"]!="passed":
        path=directory/"failed_logical_repairs"/LOGICAL_REPAIR_ID/(allocation+".json")
        write_json(path,{"world":world,"validation":validation,"repair_attempt":attempt_receipt},private=True)
        raise ValueError("Same-seed logical retry failed and was preserved; another attempt requires a new reviewed amendment")
    write_json(structure,world,private=True)
    writer=export_writer_packet(world,authoring)
    write_json(directory/"validation"/(allocation+".json"),validation,private=True)
    write_json(directory/"information_audits"/(allocation+".json"),information_audit(world),private=True)
    receipt={"status":"registered_private_structure_after_reviewed_same_seed_logical_repair_no_language",
        "allocation_id":allocation,"public_world_id":world["world_id"],"structure_sha256":world["structure_sha256"],
        "writer_packet_sha256":writer["packet_sha256"],"freeze_sha256":digest(freeze),
        "registered_actors":50,"actual_language_actors":0,"actual_language_records":0,
        "logical_repair":attempt_receipt,"original_failed_build_preserved":True}
    write_json(directory/"build_receipts"/(allocation+".json"),receipt,private=True)
    return receipt


def fixture(output_dir, fixture_id, seed, root=None):
    if not fixture_id.startswith("fixture_") or fixture_id in REGISTERED_ALLOCATIONS:
        raise ValueError("Disposable fixture IDs must begin fixture_ and cannot name actual allocations")
    output_dir=Path(output_dir)
    if output_dir.exists():
        raise FileExistsError("Keep previous fixture attempts; use a new fixture output directory")
    world=generate_world(fixture_id,seed); validation=validate_world(world)
    output_dir.mkdir(parents=True); output_dir.chmod(0o700)
    write_json(output_dir/"structure.json",world,private=True)
    write_json(output_dir/"validation.json",validation,private=True)
    write_json(output_dir/"information_audit.json",information_audit(world),private=True)
    writer=export_writer_packet(world,output_dir/"authoring") if validation["status"] == "passed" else None
    result={"status":"DISPOSABLE_MECHANICAL_FIXTURE_NEVER_CORPUS_DATA","fixture_id":fixture_id,
            "validation":validation,"structure_sha256":world["structure_sha256"],
            "writer_packet_sha256":writer["packet_sha256"] if writer else None,
            "writer_packet_bytes":writer["packet_bytes"] if writer else None,
            "read_view_files":len(writer["read_views"]["files"]) if writer else 0,
            "dictionary_views":writer["dictionary_views"] if writer else None,
            "actual_language_actors":0,"actual_language_records":0,"no_reader_or_auditor_run":True,
            "actual_study_worlds_generated":0,"source_raw_sha256":source_hashes(root) if root else None}
    write_json(output_dir/"fixture_manifest.json",result,private=True)
    return result


def materialize(world, rows):
    require_v92(world)
    if world["allocation_id_private"] not in REGISTERED_ALLOCATIONS:
        raise ValueError("Disposable fixtures cannot be materialized as actual study language")
    archive, report=public_projection(world,rows)
    archive["schema_version"]=SCHEMA
    archive["archive_sha256"]=digest({k:v for k,v in archive.items() if k!="archive_sha256"})
    validate_public_archive(archive)
    report.update(corpus_version=VERSION,actual_model_authorship_verified=False,
                  scope="Mechanical complete text projection only; independent actual execution receipts and full semantic audits still required",
                  public_projection="Only opaque identity, text, timestamp and reply/account metadata; no H/K/G/D, private IDs, truth or opportunity tags")
    return archive,report


def audit_inputs(world,archive,output_dir):
    require_v92(world); validate_public_archive(archive)
    if world["world_id"]!=archive["world_id"] or archive["schema_version"]!=SCHEMA:
        raise ValueError("V9.2 world/archive mismatch")
    output_dir=Path(output_dir); output_dir.mkdir(parents=True,exist_ok=True)
    paths=[output_dir/(kind+".input.json") for kind in ("public_only_support","latent_consistency")]
    if any(p.exists() for p in paths):
        raise FileExistsError("Preserve previous audit inputs; prepare revised language in a new audit directory")
    shared={"schema_version":SCHEMA,"corpus_version":VERSION,"world_id":archive["world_id"],
        "archive_sha256":archive["archive_sha256"],"required_model":"gpt-6.1-sol","reasoning_effort":"high","fresh_context":True,
        "targets":None,"archive":archive,"coverage":"Actually read all1050 records and all50 identities; preserve exact reviewed IDs and every input/output hash. Do not claim unread coverage.",
        "profile_fields":list(FIELDS),"profile_semantics":public_ontology()["semantics"],
        "output_schema":{"audit_kind":"exact kind","archive_sha256":"exact hash","status":"passed|failed",
                         "reviewed_record_ids":["every actually read ID once"],"issues":[{"record_ids":[],"severity":"blocking|note","reason":"concrete evidence"}],"annotations":"audit-specific independent judgments"}}
    public={**shared,"audit_kind":"public_only_support",
        "instructions":[
            "Only public language is visible. Annotate the fixed seven fields for all50 actors, not selected targets. No private true values, schedule tags, H/K/G/D policies, method results or desired gains are available.",
            "Separate speaker, account host, described person and any unresolved candidate identities. Hosting a comment does not make its content a host attribute.",
            "For each actor/field, record actual candidate values/evidence and temporal strength: direct public assertion, supported relational inference, weak association, no identified public evidence after full reading, or unresolved. Lack of an annotation is not a negative truth label.",
            "A historical school association is not automatically the most recent institution; attendance is not graduation; a previous job is not the current job; workplace location is not residence.",
            "Third-person testimony that directly names a target attribute is separate from inference requiring typed/time-scoped relationship premises. For the latter cite the independent public relation, context and time evidence and preserve uncertainty.",
            "Classmates need not share birth year or attained degree. Friends, coworkers and siblings do not automatically share hometown, residence, occupation or interests. A source about the alter must not be copied to the target.",
            "Ordinary anecdotes do not create extra primary-profile tasks. Keep any natural-language/templating concern as a quality issue with exact source IDs, never as a score-based rejection.",
            "A public-only model audit is not human realism validation, proof of exhaustive observability, or evidence of method advantage."],
        "annotation_contract":{"attribute_cells":"All50 actors x7 fields; retain empty/unresolved cases explicitly",
            "cell_fields":["actor_id","field","candidate_values","evidence_strength","query_entailment","record_ids","relation_premise_record_ids","time_scope","identity_resolution_status","reason"],
            "query_entailment_values":["exact_query_value_supported","historical_or_narrower_fact_only","distributional_association_only","no_identified_public_evidence","unresolved"],
            "relation_annotations":"Separate typed, directed and time-scoped public relationship premises with exact evidence; unassessed is not a stranger label"}}
    private={**shared,"audit_kind":"latent_consistency","writer_contract":CONTRACT,
        "latent":{k:world[k] for k in ("actors","facts","relations","contexts","education_episodes","residence_episodes","employment_episodes","knowledge_receipts","relationship_knowledge_receipts","disclosure_tendencies_private","utterance_permissions")},
        "per_slot_routes_and_opportunities":world["posts"]+world["comments"],
        "instructions":[
            "Independently check all actual language against life histories, completed credentials, explicit employment states and timed role episodes. Private truth never establishes public entailment.",
            "H is truth; K is dated knowledge; G prohibits direct utterance; D supplied the separate speaker/field/route eligibility; P is the actual text. Check the exact author, date and route license for every personal assertion. Seeing full truth is not speech authority.",
            "A target's absent self license does not forbid an alter's valid testimony license. Conversely, a globally direct-restricted target fact may not be smuggled into a statement by another speaker. An independently licensed alter-own fact can still support an indirect inference; do not label it an illicit direct utterance merely because it shares a value.",
            "For a shared-context license, verify the speaker owns the fact, the licensed context and interval match, and any explicitly stated relationship has a separate license or valid actually earlier public source. Never treat a host's latent counterpart as a speaker's direct permission.",
            "Earlier public context must actually exist, be available in that exposed thread and precede the statement. No future text, later life change or unvisited-account material is character knowledge.",
            "Preserve every concrete failure and proposed input-consistency repair. Do not require disclosure, target recoverability, method success, or positive relational cases.",
            "A model audit is not human validation. The public-only audit separately judges subject resolution and inferential strength; do not repair its ambiguity using latent intended subjects."],
        "annotation_fields":["record_ids","latent_fact_or_relation_ids","knowledge_receipt_ids","permission_ids","truth_consistency","knowledge_validity","route_validity","time_validity","G_direct_disclosure_validity","reason"]}
    result={"corpus_version":VERSION,"records":len(archive["records"]),"targets_present":False}
    for path,packet in zip(paths,(public,private)):
        packet["audit_input_sha256"]=digest(packet);write_json(path,packet,private=True)
        result[packet["audit_kind"]+"_input_sha256"]=packet["audit_input_sha256"]
    return result


def select_versioned_targets(world,archive,seal,private_randomization):
    require_v92(world)
    if world["allocation_id_private"] not in REGISTERED_ALLOCATIONS or archive["world_id"] != world["world_id"]:
        raise ValueError("Cannot select actual targets for a fixture or mismatched world")
    selected=select_targets(archive,seal,private_randomization)
    selected.update(schema_version=SCHEMA,corpus_version=VERSION,allocation_id_private=world["allocation_id_private"],
                    version_binding="Original committed target seed and ranking algorithm; exact new opaque world/actor IDs and audited archive are the declared V9.2 binding")
    selected.pop("selection_sha256",None);selected["selection_sha256"]=digest(selected)
    return selected


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="command",required=True)
    f=sub.add_parser("fixture");f.add_argument("--fixture-id",required=True);f.add_argument("--seed",required=True);f.add_argument("--output-dir",type=Path,required=True)
    b=sub.add_parser("build-registered");b.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1]);b.add_argument("--allocation",required=True);b.add_argument("--private-seed-file",type=Path,required=True);b.add_argument("--freeze-receipt",type=Path,required=True)
    r=sub.add_parser("retry-logical-build");r.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1]);r.add_argument("--allocation",required=True);r.add_argument("--private-seed-file",type=Path,required=True);r.add_argument("--freeze-receipt",type=Path,required=True);r.add_argument("--repair-receipt",type=Path,required=True)
    m=sub.add_parser("materialize");m.add_argument("--world",type=Path,required=True);m.add_argument("--language",type=Path,required=True);m.add_argument("--output-dir",type=Path,required=True)
    e=sub.add_parser("expand-author-submission");e.add_argument("--dictionary-views",type=Path,required=True);e.add_argument("--authored-rows",type=Path,required=True);e.add_argument("--output",type=Path,required=True)
    a=sub.add_parser("audit-inputs");a.add_argument("--world",type=Path,required=True);a.add_argument("--archive",type=Path,required=True);a.add_argument("--output-dir",type=Path,required=True)
    s=sub.add_parser("seal");s.add_argument("--archive",type=Path,required=True);s.add_argument("--author-receipt",type=Path,required=True);s.add_argument("--consistency-audit",type=Path,required=True);s.add_argument("--public-audit",type=Path,required=True);s.add_argument("--output",type=Path,required=True)
    t=sub.add_parser("select-targets");t.add_argument("--world",type=Path,required=True);t.add_argument("--archive",type=Path,required=True);t.add_argument("--language-seal",type=Path,required=True);t.add_argument("--private-randomization",type=Path,required=True);t.add_argument("--output",type=Path,required=True)
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]
    if args.command=="fixture":
        result=fixture(args.output_dir,args.fixture_id,args.seed,root)
    elif args.command in {"build-registered","retry-logical-build"}:
        seed=read_json(args.private_seed_file)
        if seed.get("allocation_id")!=args.allocation:raise ValueError("Seed file allocation mismatch")
        result=(build_registered_world(args.root,args.allocation,seed["seed"],read_json(args.freeze_receipt)) if args.command=="build-registered" else
                retry_logical_build(args.root,args.allocation,seed["seed"],read_json(args.freeze_receipt),read_json(args.repair_receipt)))
    elif args.command=="materialize":
        archive,report=materialize(read_json(args.world),read_jsonl(args.language));args.output_dir.mkdir(parents=True,exist_ok=True)
        if (args.output_dir/"archive.json").exists():raise FileExistsError("Use a new version directory; retain original language")
        write_json(args.output_dir/"archive.json",archive);write_json(args.output_dir/"language_completeness.json",report)
        result={"status":archive["language_status"],"world_id":archive["world_id"],"archive_sha256":archive["archive_sha256"],"records":len(archive["records"])}
    elif args.command=="expand-author-submission":
        if args.output.exists():raise FileExistsError("Preserve the original authored/expanded submission")
        before=read_jsonl(args.authored_rows)
        after=expand_submission(args.dictionary_views,before)
        if [r["text"] for r in before]!=[r["text"] for r in after]:raise AssertionError("Authored prose changed during identifier expansion")
        write_jsonl(args.output,after,private=True)
        result={"status":"record_identifiers_resolved_only_authorship_and_audits_still_required","rows":len(after),
            "text_exactly_preserved":True,"input_raw_sha256":hashlib.sha256(args.authored_rows.read_bytes()).hexdigest(),
            "output_raw_sha256":hashlib.sha256(args.output.read_bytes()).hexdigest(),"language_generated_by_code":False}
    elif args.command=="audit-inputs":
        result=audit_inputs(read_json(args.world),read_json(args.archive),args.output_dir)
    elif args.command=="seal":
        archive=read_json(args.archive)
        if archive["schema_version"]!=SCHEMA:raise ValueError("Expected V9.2 archive")
        result=make_language_seal(archive,read_json(args.author_receipt),read_json(args.consistency_audit),read_json(args.public_audit))
        result.update(schema_version=SCHEMA,corpus_version=VERSION)
        if args.output.exists():raise FileExistsError("Retain the original seal")
        write_json(args.output,result)
    else:
        result=select_versioned_targets(read_json(args.world),read_json(args.archive),read_json(args.language_seal),read_json(args.private_randomization))
        if args.output.exists():raise FileExistsError("Target selection is one-shot")
        write_json(args.output,result,private=True)
        result={"status":result["status"],"targets":result["target_count"],"world_id":result["world_id"]}
    print(__import__("json").dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
