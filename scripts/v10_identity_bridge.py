"""Contrast direct full-text review with field-level identity evidence on fictional episodes."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_episode_extension import view
from scripts.v10_study import LOCAL, RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import load, save
from src.v10_episodes import FIELDS, score, visible_ids
from src.v8_evaluation import prf


SEEDS = tuple(RESEARCH / f"identity_bridge_seeds_{source}.json" for source in ("a", "b"))
CORPUS = RESEARCH / "identity_bridge_worlds.json"
REFERENCE = RESEARCH / "identity_bridge_independent_reference.json"
BLIND_REFERENCES = tuple(RESEARCH / f"identity_bridge_blind_{fold}.json" for fold in ("a", "b"))
PROTOCOL = RESEARCH / "identity_bridge_registration.md"
VARIANTS = ("linked", "unknown", "other")
ARMS = ("direct_draft", "direct_review", "bridge_review")
GUIDANCE = ("再次检查每条人物参与和具体职责的证据。区分该活动的事实、原文明示的行动者，"
            "以及材料是否把行动者与目标绑定。只有完全同名时，检查出处是否指同一人；如果身份依赖不同来源的关联，"
            "引文需要同时给出关联和行动。引用原文真实 ID，不因另一人有该角色就判定目标缺席。"
            "明确同一个人、明确不同、无法确定分别处理。身份充分时保留有据结论，缺证时只留空受影响的字段。"
            "仍从全文自行增删、合并或拆分事件，核对顺序和状态。保持既定输出结构。")


def develop(seed, variant):
    family = seed["id"]
    key = sha256(f"V10/identity-bridge/{family}/{variant}".encode()).hexdigest()[:16]
    switch = seed["switch"]
    pages = []
    modified = 0
    for original in seed["pages"]:
        page = {"id": original["id"], "author": original["author"], "lines": []}
        for row in original["lines"]:
            critical = row["id"] == switch["line_id"]
            text = switch["variants"][variant] if critical else row["text"]
            page["lines"].append({"id": row["id"], "text": text})
            modified += critical
        pages.append(page)
    if modified != 1 or len(set(switch["variants"].values())) != 3:
        raise ValueError(f"Expected one unique manipulated line and three distinct versions in {family}")
    ids = [line["id"] for page in pages for line in page["lines"]]
    if len(set(ids)) != len(ids) or len({p["id"] for p in pages}) != len(pages):
        raise ValueError(f"Duplicate visible page or evidence id in {family}")
    return {"id": key, "target": seed["target"], "pages": pages}


def prepare():
    seeds = [row for batch in SEEDS for row in load(batch)["seeds"]]
    if len(seeds) != 8 or len({seed["id"] for seed in seeds}) != len(seeds):
        raise ValueError("Expected eight separately authored fictional families")
    if Counter(seed["language"] for seed in seeds) != {"en": 4, "zh": 4}:
        raise ValueError("Expected four independent stories from each writing language")
    private = []
    for seed in seeds:
        for variant in VARIANTS:
            visible = develop(seed, variant)
            private.append(visible | {"family": seed["id"], "variant": variant, "language": seed["language"],
                                      "switch_line": seed["switch"]["line_id"]})
    worlds = sorted(private, key=lambda w: w["id"])
    save(CORPUS, {"worlds": worlds})
    save(LOCAL / "identity_bridge_blind.json", {"worlds": [{key: w[key] for key in ("id", "target", "pages")} for w in worlds]})


def verify_references():
    worlds = {w["id"]: w for w in load(CORPUS)["worlds"]}
    rows = [w for batch in BLIND_REFERENCES for w in load(batch)["worlds"]]
    candidate = {w["id"]: w for w in rows}
    if len(candidate) != len(rows) or worlds.keys() != candidate.keys():
        raise ValueError("Blind identity references do not fully cover the disjoint projections")
    for key, reference in candidate.items():
        world = worlds[key]
        known = visible_ids(world["pages"])
        events = {event["id"]: event for event in reference["events"]}
        if len(events) != len(reference["events"]) or reference["anchor_event"] not in events:
            raise ValueError(f"Missing or ambiguous anchor in identity reference {key}")
        for event in events.values():
            if set(event["fields"]) != set(FIELDS) or not set(event["member_lines"]) <= known:
                raise ValueError(f"Invalid open-event reference in {key}")
            for field in event["fields"].values():
                witnesses = [set(row) for row in field["supports"]]
                if (any(not witness or not witness <= known for witness in witnesses)
                        or any(a < b for a in witnesses for b in witnesses)
                        or (field["value"] is not None) != bool(witnesses)):
                    raise ValueError(f"Missing, invalid or nonminimal field support in {key}")
        anchor = events[reference["anchor_event"]]["fields"]["role"]
        if world["variant"] == "linked":
            if anchor["value"] is None or any(world["switch_line"] not in cites for cites in anchor["supports"]):
                raise ValueError(f"The changed line was not independently judged necessary for the linked role: {key}")
        elif anchor["value"] is not None:
            raise ValueError(f"A control still supports the original role independently: {key}")
    save(REFERENCE, {"worlds": sorted(candidate.values(), key=lambda w: w["id"])})


def prompt(world, draft, arm):
    visible = {"target": world["target"], "pages": world["pages"]}
    out = view(visible, draft, "direct_review" if arm == "bridge_review" else arm)
    if arm == "bridge_review":
        out["instructions"] += GUIDANCE
    return out


def grade(answer, reference, pages):
    measure = score(answer, reference["events"], pages)
    anchored = [rec for rec in measure["records"] if rec["reference"] == reference["anchor_event"]]
    facets = {field: anchored[0]["field_outcomes"][field] for field in ("participation", "role")} if anchored else {}
    counter = Counter(facets.values())
    measure["bridge"] = {"supported": counter["supported"],
                         "unsupported": counter["bad_citations"] + counter["wrong_or_unsupported_value"],
                         "blank": counter["correct_unknown"] + counter["missing_value"],
                         "blank_when_supported": counter["missing_value"],
                         "correctly_unknown": counter["correct_unknown"],
                         "anchors_found": len(anchored)}
    measure["bridge_outcomes"] = facets
    measure["anchor_reference"] = reference["anchor_event"]
    return measure


def paired(metrics, key, candidate="bridge_review", baseline="direct_review"):
    differences = []
    for family in metrics.values():
        arms = family.get(candidate), family.get(baseline)
        if not all(arms):
            continue
        first, second = arms[0][key], arms[1][key]
        differences.append(first - second)
    return _paired(differences)


def summary(worlds, results):
    nested = {}
    totals = {arm: {"event_detection": Counter(), "strict_events": Counter(), "bridge_fields": Counter()} for arm in ARMS}
    common = {}
    asserted = {"supported", "bad_citations", "wrong_or_unsupported_value"}
    for world in worlds:
        key, family = world["id"], world["family"]
        current = nested.setdefault(family, {})
        for arm, row in results.get(key, {}).items():
            target = current.setdefault(arm, Counter())
            for item in ("event_detection", "strict_events"):
                totals[arm][item].update({k: row[item][k] for k in ("tp", "fp", "fn")})
            bridge = row["bridge"]
            totals[arm]["bridge_fields"].update({world["variant"] + "_" + k: v for k, v in bridge.items()})
            totals[arm]["bridge_fields"].update({
                "open_misses": len(row["missed_events"]), "merge_predictions": len(row["merge_predictions"]),
                "split_events": len(row["split_events"]), "format_errors": row["format_errors"],
                "other_supported_target_fields": sum(rec["field_outcomes"][field] == "supported" for rec in row["records"]
                    if rec["reference"] is not None and rec["reference"] != row["anchor_reference"] for field in ("participation", "role")),
            })
            target.update({"conditions": 1, "supported": bridge["supported"], "unsupported": bridge["unsupported"],
                           "blank_when_supported": bridge["blank_when_supported"], "correctly_unknown": bridge["correctly_unknown"],
                           "open_events_detected": row["event_detection"]["tp"]})
        allowed = ("direct_review", "bridge_review")
        reviewed = results.get(key, {})
        if all(arm in reviewed for arm in allowed):
            fields = {arm: reviewed[arm]["bridge_outcomes"] for arm in allowed}
            both_asserted = {name for name in ("participation", "role") if all(fields[arm].get(name) in asserted for arm in allowed)}
            cell = common.setdefault(world["variant"], {"fields_answered_by_both": 0, "strictly_unsupported": Counter(), "wrong_or_unknown_value": Counter()})
            cell["fields_answered_by_both"] += len(both_asserted)
            for arm in allowed:
                cell["strictly_unsupported"][arm] += sum(fields[arm][name] != "supported" for name in both_asserted)
                cell["wrong_or_unknown_value"][arm] += sum(fields[arm][name] == "wrong_or_unsupported_value" for name in both_asserted)
    family_totals = {f: {a: c for a, c in by_arm.items() if c["conditions"] == 3} for f, by_arm in nested.items()}
    for counts in totals.values():
        for mode in ("event_detection", "strict_events"):
            raw = counts[mode]
            counts[mode] = prf(raw["tp"], raw["fp"], raw["fn"])
    return {"by_arm": totals, "common_answered_fields": common, "family_counts": family_totals, "paired": {key: paired(family_totals, key)
            for key in ("supported", "unsupported", "blank_when_supported", "correctly_unknown", "open_events_detected")}}


def experiment():
    worlds = load(CORPUS)["worlds"]
    independent = {w["id"]: w for w in load(REFERENCE)["worlds"]}
    if independent.keys() != {w["id"] for w in worlds}:
        raise ValueError("Reference must cover every anonymized fictional version")
    study = StudyReader("identity-bridge")
    study.seal(worlds, [CORPUS, REFERENCE, PROTOCOL, Path(__file__), ROOT / "scripts/v10_episode_extension.py",
                        ROOT / "src/v10_episodes.py", ROOT / "scripts/v10_study.py"])
    responses = {}
    for world in worlds:
        key = world["id"]
        reference = independent[key]
        reviews = responses.setdefault(key, {})

        def scoring(answer):
            return grade(answer, reference, world["pages"])

        first, draft = study.run_packet(key, "direct_draft", prompt(world, None, "direct_draft"), reference, scoring)
        if first is None:
            continue
        reviews["direct_draft"] = first["metrics"]
        for arm in sorted(ARMS[1:], key=lambda arm: sha256(f"{key}/{arm}".encode()).digest()):
            result, _ = study.run_packet(key, arm, prompt(world, draft, arm), reference, scoring)
            if result is not None:
                reviews[arm] = result["metrics"]
    study.finish(len(worlds) * len(ARMS), {**summary(worlds, responses), "worlds": responses,
        "resource": cost_by_arm(study.receipts), "scope": "New fictional families, three paired visible variants per family. Development only."})


if __name__ == "__main__":
    if sys.argv[1:] == ["--prepare"]:
        prepare()
    elif sys.argv[1:] == ["--verify-references"]:
        verify_references()
    elif not sys.argv[1:]:
        experiment()
    else:
        raise SystemExit("Usage: v10_identity_bridge.py [--prepare | --verify-references]")
