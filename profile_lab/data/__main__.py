"""Build reproducible graph artifacts and prepare independent-review packets."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile

from .audit import audit
from .facts import ATTRIBUTE_KEYS
from .generator import STAGES, generate
from .synthpai import adapt
from profile_lab.navigation import PublicGraph


def write_json(path, payload, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as out:
        temporary = Path(out.name)
        json.dump(payload, out, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        out.write("\n")
    temporary.chmod(mode)
    temporary.replace(path)
    return sha256(path.read_bytes()).hexdigest()


def independent_queue(public, truth):
    targets = {target_id for group in truth["groups"] for target_id in group["target_ids"]}
    return {
        "version": public["version"], "label_origin": "independent_public_review",
        "status": "unreviewed", "users": [{
            "target_id": person["id"], "status": "unreviewed", "preselected": person["id"] in targets,
            "attributes": {key: [{
                "value": None, "status": "unreviewed", "witnesses": [], "counterexamples": [],
            }] for key in ATTRIBUTE_KEYS},
            "events": [],
        } for person in public["users"]],
    }


def build(stage, private_root, demo_public):
    seed = STAGES[stage][2]
    if seed is None:
        key = private_root / "benchmark_seed.json"
        if key.is_file():
            seed = json.loads(key.read_text())["seed"]
        else:
            previous = private_root / STAGES[stage][0] / "manifest.json"
            if previous.is_file():
                raise ValueError("Restore the private benchmark seed before rebuilding a version")
            seed = secrets.randbits(128) or 1
            write_json(key, {"seed": seed})
    public, truth, plans, authored = generate(stage, private_seed=seed)
    version = public["version"]
    directory = private_root / version
    report = audit(public, truth, plans, authored, stage)
    artifacts = {
        "public.json": public, "truth.json": truth, "publication_plan.json": plans,
        "authored_support.json": authored, "program_audit.json": report,
    }
    review_path = directory / "independent_support.json"
    if review_path.is_file():
        previous = json.loads(review_path.read_text())
        if previous["status"] != "unreviewed":
            current = json.loads((directory / "manifest.json").read_text())
            for name, payload in artifacts.items():
                encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
                if current["sha256"][name] != sha256(encoded.encode()).hexdigest():
                    raise ValueError("Reviewed material changed. Build a new dataset version.")
    else:
        write_json(review_path, independent_queue(public, truth))
    hashes = {name: write_json(directory / name, payload) for name, payload in artifacts.items()}
    manifest = {
        "version": version, "stage": stage, "seed": seed, "window": public["window"],
        "groups_by_split": dict(Counter(group["split"] for group in truth["groups"])),
        "generation": "procedural Chinese dialogue from a pre-authored fictional ledger",
        "official_confirmation": "blocked_pending_independent_public_review",
        "counts": report["counts"], "sha256": hashes,
        "review_preselected_targets": report["counts"]["preselected_targets"],
    }
    write_json(directory / "manifest.json", manifest)
    if stage == "demo":
        write_json(demo_public, public, mode=0o644)
    return {k: v for k, v in manifest.items() if k != "seed" or stage != "benchmark"}


def export_review(private_root, stage, split, number, destination):
    version = STAGES[stage][0]
    directory = private_root / version
    public = json.loads((directory / "public.json").read_text())
    truth = json.loads((directory / "truth.json").read_text())
    groups = [group for group in truth["groups"] if group["split"] == split]
    group = groups[number - 1]
    users = [row for row in public["users"] if row["group_id"] == group["id"]]
    user_ids = {row["id"] for row in users}
    posts = [row for row in public["posts"] if row["author_id"] in user_ids]
    post_ids = {row["id"] for row in posts}
    comments = [row for row in public["comments"] if row["post_id"] in post_ids]
    packet = {
        "version": public["version"], "group_id": group["id"], "target_ids": group["target_ids"],
        "scope": "complete_public_group", "window": public["window"], "synthetic": True,
        "users": users, "posts": posts, "comments": comments,
    }
    return {"path": str(destination), "sha256": write_json(destination, packet),
            "public_counts": [len(users), len(posts), len(comments)]}


def validate(version, private_root, demo_public):
    if version not in {entry[0] for entry in STAGES.values()}:
        raise ValueError("Unknown dataset version")
    folder = private_root / version
    if not (folder / "manifest.json").is_file():
        if version != "profile_demo_v1":
            raise ValueError("Build the selected dataset before validation")
        graph = PublicGraph(json.loads(demo_public.read_text()))
        return {"version": version, "scope": "public_graph",
                "users": len(graph.users), "posts": len(graph.posts), "comments": len(graph.comments),
                "sha256": sha256(demo_public.read_bytes()).hexdigest()}
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, checksum in manifest["sha256"].items():
        if sha256((folder / name).read_bytes()).hexdigest() != checksum:
            raise ValueError("Dataset artifact failed SHA-256: " + name)
    contents = [json.loads((folder / name).read_text()) for name in (
        "public.json", "truth.json", "publication_plan.json", "authored_support.json")]
    PublicGraph(contents[0])
    report = audit(*contents, manifest["stage"])
    if json.loads(json.dumps(report)) != json.loads((folder / "program_audit.json").read_text()):
        raise ValueError("Structural audit did not reproduce")
    return {"verified_files": len(manifest["sha256"]), "version": version,
            "scope": "structural", "counts": report["counts"],
            "independent_review": manifest["official_confirmation"]}


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_cmd = commands.add_parser("build", help="Generate, verify and write one stage")
    build_cmd.add_argument("--stage", required=True, choices=STAGES)
    build_cmd.add_argument("--private-root", type=Path, default=Path("artifacts/local/profile_lab"))
    build_cmd.add_argument("--demo-public", type=Path, default=Path("datasets/profile_demo_v1/public.json"))
    validate_cmd = commands.add_parser("validate", help="Verify stored data and reproduce the structure audit")
    validate_cmd.add_argument("--dataset", required=True)
    validate_cmd.add_argument("--private-root", type=Path, default=Path("artifacts/local/profile_lab"))
    validate_cmd.add_argument("--demo-public", type=Path, default=Path("datasets/profile_demo_v1/public.json"))
    review_cmd = commands.add_parser("export-review", help="Export a blinded public-only group")
    review_cmd.add_argument("--stage", required=True, choices=STAGES)
    review_cmd.add_argument("--split", required=True)
    review_cmd.add_argument("--group", required=True, type=int)
    review_cmd.add_argument("--out", required=True, type=Path)
    review_cmd.add_argument("--private-root", type=Path, default=Path("artifacts/local/profile_lab"))
    synthpai_cmd = commands.add_parser("import-synthpai", help="Adapt the pinned local external discussion cache")
    synthpai_cmd.add_argument("--input", type=Path, default=Path("artifacts/data/synthpai/synthpai.jsonl"))
    synthpai_cmd.add_argument("--out", type=Path, default=Path("artifacts/local/profile_lab/synthpai_discussions_v1"))
    args = parser.parse_args()
    if args.command == "build":
        output = build(args.stage, args.private_root, args.demo_public)
    elif args.command == "validate":
        output = validate(args.dataset, args.private_root, args.demo_public)
    elif args.command == "export-review":
        if not 1 <= args.group <= STAGES[args.stage][1].get(args.split, 0):
            parser.error("group index outside the selected stage and split")
        output = export_review(args.private_root, args.stage, args.split, args.group, args.out)
    else:
        graph, report = adapt(args.input)
        report["public_discussions_sha256"] = write_json(args.out / "discussion.json", graph)
        write_json(args.out / "import_audit.json", report)
        output = report
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
