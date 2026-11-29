"""Compare open event recovery that does or does not explicitly link count and occurrence evidence."""

import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_core_transfer_corpus import BLIND as TRANSFER_BLIND
from scripts.v10_episode_extension import view
from scripts.v10_interaction_channels import REFERENCE as TRANSFER_REFERENCE
from scripts.v10_natural_calibration import BLIND as CALIBRATION_BLIND, REFERENCE as CALIBRATION_REFERENCE
from scripts.v10_replay import inputs
from scripts.v10_study import EFFORT, LOCAL, MODEL, RESEARCH, RESULTS, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired, controller_receipt
from src.study_io import digest, load, save
from src.v8_evaluation import prf
from src.v10_episodes import canonical, reference_for_pages, score
from src.v10_navigation import Navigation


TRACK = "open-occurrences"
BLIND = LOCAL / "open_occurrences_reference_blind"
REFERENCE_PARTS = tuple(RESEARCH / f"open_occurrences_reference_{name}.json" for name in ("a", "b"))
PROTOCOL = RESEARCH / "open_occurrences_registration.md"
PREFLIGHT = RESULTS / "open_occurrences_preflight.json"
REPLAY = RESULTS / "open_occurrences_replay.json"
ARMS = ("direct", "separate", "unlinked")
FINAL_SCHEMA = (
    '上面的 events 结构继续使用，每个场次附加 "anchors":[{"line":"ID","quote":"区分该场的逐字片段"}]，'
    '没有可辨片段可用空数组。若同一句确实区分两个场次，各引该句内对应片段。'
    '顶层增加 "counts":[{"family":"原语种类名","count":2,"citations":["ID"]}]，'
    '只收明确声称的实际总次数，区别场内重复和计划，未述总次数给空数组。'
    '次数概述无逐场根据时保留次数，但不把未知的场次或角色当作已定位。最终只输出 events 与 counts。'
)
EXTRACT = (
    '读完整原文，在不知道场次数目的情况下寻找每个候选经历、显式次数和可区分日期/地点/具体实例。'
    '为证据引逐字片段、行 ID 及可支持的状态、对象和动作。无证据留空。不要返回最终报告。'
)
EVIDENCE_SCHEMA = (
    '返回 JSON {"families":[{"name":"候选类别","counts":[{"line":"ID","quote":"逐字","count":2}],'
    '"instances":[{"anchors":[{"line":"ID","quote":"逐字"}],"claims":[{"line":"ID","quote":"逐字"}]}]}]}。'
    '范围性概述只登记到 counts，不生成占位场次。计划及改期线索也核对。'
)
UNLINKED_SCHEMA = (
    '返回 JSON {"evidence":[{"kind":"count/anchor/status/participation/role","line":"ID","quote":"逐字"}]}。'
    '逐条展开，无需事先按活动族归并。计划及改期线索也核对。'
)


def cases():
    worlds = load(CALIBRATION_BLIND)["worlds"]
    worlds += [world for language in ("zh", "en") for world in load(TRANSFER_BLIND / f"{language}.json")["worlds"]]
    if len({world["id"] for world in worlds}) != 8 or len(worlds) != 8:
        raise ValueError("Expected eight registered worlds")
    panels = {}
    for world in worlds:
        nav = Navigation(world | {"budget": len(world["pages"]) - len(world["roots"])})
        full = next(path for path in nav.search() if set(path) == nav.public.keys())
        panels[world["id"]] = {"target": world["target"], "pages": [{"id": page["id"], "author": page["author"],
                              "lines": page["lines"]} for page in nav.observation(full)["pages"]]}
    return panels


def prepare_blind():
    items = sorted(cases().items())
    partitions = [dict(items[::2]), dict(items[1::2])]
    # A reviewer recognized their own prior writing before assessing this case.
    authored = "dd6d28ad8f"
    partitions[0][authored] = partitions[1].pop(authored)
    for name, worlds in zip(("a", "b"), partitions, strict=True):
        save(BLIND / f"{name}.json", {"worlds": worlds})
    print("Exported eight full-text fictional cases to two independent packets.")


def references(panels):
    events = {row["id"]: row["events"] for path in (CALIBRATION_REFERENCE, TRANSFER_REFERENCE)
              for row in load(path)["worlds"]}
    auxiliary = {}
    for name, part in zip(("a", "b"), REFERENCE_PARTS, strict=True):
        annotations = load(part)["worlds"]
        if annotations.keys() != load(BLIND / f"{name}.json")["worlds"].keys() or auxiliary.keys() & annotations.keys():
            raise ValueError("The independent reference coverage differs from the blind assignment")
        auxiliary |= annotations
    if events.keys() != panels.keys() or auxiliary.keys() != panels.keys():
        raise ValueError("Every world needs both independently labeled events and count/anchor review")
    assigned = {}
    for key, panel in panels.items():
        lines = {line["id"]: line["text"] for page in panel["pages"] for line in page["lines"]}
        review = auxiliary[key]
        if len(reference_for_pages(events[key], lines.keys())) != len(events[key]) or any(
                type(row["count"]) is not int or row["count"] < 2 or not row["citations"]
                or not set(row["citations"]) <= lines.keys() for row in review["counts"]):
            raise ValueError(f"Invalid count reference in {key}")
        for line, anchors in review["shared_anchors"].items():
            if line not in lines or len({row["occurrence_time"] for row in anchors}) < 2 or any(
                    not row["quote"] or row["quote"] not in lines[line] for row in anchors):
                raise ValueError(f"Invalid shared anchor reference in {key}: {line}")
        assigned[key] = {"events": events[key], **review}
    return assigned


def preflight():
    panels = cases()
    refs = references(panels)
    receipt = load(RESULTS / "reading-length.json")
    healthy = ((receipt["reader"], receipt["effort"]) == (MODEL, EFFORT)
               and receipt["registered"] == receipt["verified"] and not receipt["quota_signal"]
               and receipt["incremental_usd"] == 0)
    counts = sum(len(review["counts"]) for review in refs.values())
    shared = sum(len(review["shared_anchors"]) for review in refs.values())
    expected = len(panels) * len(ARMS) * 2
    if not counts or not shared:
        raise ValueError("Pilot needs both a genuine aggregate count and a shared occurrence anchor before dispatch")
    save(PREFLIGHT, {"panel_sha": digest(panels), "reference_sha": digest(refs), "resource_ready": healthy,
                     "worlds": len(panels), "count_claims": counts, "shared_anchor_lines": shared,
                     "expected_calls": expected, "formal_unlocked": False})
    controller_receipt("BATCH_COMPLETE" if healthy else "RESOURCE_BLOCKED", [PREFLIGHT])


def packet(panel, arm, step, draft=None):
    if step == "first" and arm != "direct":
        return panel | {"instructions": EXTRACT + (EVIDENCE_SCHEMA if arm == "separate" else UNLINKED_SCHEMA)}
    first = view(panel, None, "direct_draft")
    first["instructions"] += FINAL_SCHEMA
    if step == "final":
        first["draft"] = draft
        first["instructions"] += ("从全文重新审查并完整登记，草稿只用于启发。"
                                  "允许独立发现首轮遗漏，合并、拆分或拒绝候选。")
        if arm == "separate":
            first["instructions"] += ("审查每个活动族的次数与具体场次证据。"
                                      "按独立的场次锚点决定哪些归属适用，不要把一个族的活动次数当作实例清单。")
    return first


def decode_final(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("events"), list):
        return [], [], 1
    format_errors = int(set(raw) != {"events", "counts"})
    counts = raw.get("counts")
    if not isinstance(counts, list):
        counts = []
        format_errors += 1
    return raw["events"], counts, format_errors


def grade(raw, truth, pages):
    rows, counts, errors = decode_final(raw)
    lines = {line["id"]: line["text"] for page in pages for line in page["lines"]}
    outputs = [row if not isinstance(row, dict) else {k: v for k, v in row.items() if k != "anchors"} for row in rows]
    result = score({"events": outputs}, truth["events"], pages)
    resolved_quotes = missing_quotes = invalid_anchors = 0
    unclaimed = set(range(len(truth["counts"])))
    correct = 0
    for prediction in counts:
        if (not isinstance(prediction, dict) or not isinstance(prediction.get("family"), str)
                or type(prediction.get("count")) is not int or not isinstance(prediction.get("citations"), list)
                or any(not isinstance(line, str) for line in prediction["citations"])):
            errors += 1
            continue
        cites = set(prediction["citations"])
        if not cites or not cites <= lines.keys():
            errors += 1
            continue
        for i in sorted(unclaimed):
            row = truth["counts"][i]
            if (prediction["count"] == row["count"] and cites == set(row["citations"])
                    and canonical(prediction["family"]) in {canonical(v) for v in (row["family"], *row["aliases"])}):
                unclaimed.remove(i)
                correct += 1
                break
    # Shared references get virtual membership rows only in this sensitivity calculation.
    # The official field evidence and the official frozen score remain untouched.
    expanded_pages = deepcopy(pages)
    alternate_truth = deepcopy(truth["events"])
    alternate_outputs = deepcopy(outputs)
    expanded = {}
    for line, candidates in truth["shared_anchors"].items():
        supported = {}
        for entry in candidates:
            eligible = [e for e in alternate_truth if e["fields"]["time"]["value"] == entry["occurrence_time"]
                        and line in e["member_lines"]]
            if len(eligible) != 1:
                continue
            event = eligible[0]
            virtual = f"{line}/{digest(entry)[:12]}"
            event["member_lines"] = [virtual if item == line else item for item in event["member_lines"]]
            expanded[virtual] = {"id": virtual}
            supported[entry["quote"]] = virtual
        if not supported:
            continue
        for index, item in enumerate(rows):
            if not isinstance(item, dict) or not isinstance(item.get("member_lines"), list) or line not in item["member_lines"]:
                continue
            anchors = item.get("anchors")
            if not isinstance(anchors, list):
                anchors = []
                invalid_anchors += 1
            excerpts = [a["quote"] for a in anchors if isinstance(a, dict) and a.get("line") == line
                        and isinstance(a.get("quote"), str) and a["quote"] in lines[line]]
            matches = {virtual for quote, virtual in supported.items() if any(quote in excerpt for excerpt in excerpts)}
            if matches:
                resolved_quotes += len(matches)
                alternate_outputs[index]["member_lines"] = [
                    value for value in alternate_outputs[index]["member_lines"] if value != line] + sorted(matches)
            else:
                missing_quotes += 1
    if expanded:
        expanded_pages.append({"lines": list(expanded.values())})
    alternate = score({"events": alternate_outputs}, alternate_truth, expanded_pages)
    return {"frozen": result, "instance_anchored": alternate, "explicit_counts": prf(correct, len(counts) - correct, len(unclaimed)),
            "resolved_quotes": resolved_quotes, "missing_quotes": missing_quotes, "format_errors": errors + invalid_anchors}


def run(replay=False):
    panels = cases()
    refs = references(panels)
    preflight_data = load(PREFLIGHT)
    if (preflight_data["panel_sha"], preflight_data["reference_sha"], preflight_data["resource_ready"]) != (
            digest(panels), digest(refs), True):
        raise ValueError("The same blinded material and references must pass preflight")
    study = StudyReader(TRACK)
    if not replay:
        study.seal(panels, [Path(__file__), PROTOCOL, PREFLIGHT, *REFERENCE_PARTS, CALIBRATION_REFERENCE,
                            TRANSFER_REFERENCE, ROOT / "scripts/v10_episode_extension.py",
                            ROOT / "scripts/v10_episode_pilot.py", ROOT / "src/v10_episodes.py"])
    records, receipts = {}, []
    for key, panel in panels.items():
        truth = refs[key]
        records[key] = {}

        def read(job, supplied, reference, evaluate):
            if replay:
                found = inputs(LOCAL / TRACK / key / job)
                if found is None:
                    return None, None
                receipt, original, answer = found
                if original != supplied or receipt["reference_sha"] != digest(reference) or receipt["metrics"] != evaluate(answer):
                    raise ValueError(f"Archived packet, reference or score changed: {key}/{job}")
            else:
                receipt, answer = study.run_packet(key, job, supplied, reference, evaluate)
            if receipt:
                receipts.append(receipt)
            return receipt, answer

        for arm in sorted(ARMS, key=lambda arm: digest([key, arm])):
            first, draft = read(f"{arm}_first", packet(panel, arm, "first"), {}, lambda _: {})
            if first is None:
                continue
            final, _ = read(f"{arm}_final", packet(panel, arm, "final", draft), truth,
                            lambda answer: grade(answer, truth, panel["pages"]))
            if final:
                records[key][arm] = final["metrics"]
    paired = {}
    for arm in ("direct", "unlinked"):
        paired[f"separate_minus_{arm}"] = {}
        for index in ("frozen", "instance_anchored"):
            for name in ("event_detection", "strict_events"):
                paired[f"separate_minus_{arm}"][f"{index}_{name}_f1"] = _paired([
                    (row["separate"][index][name]["f1"] or 0) - (row[arm][index][name]["f1"] or 0)
                    for row in records.values() if {"separate", arm} <= row.keys()])
    analysis = {"worlds": records, "paired": paired, "resource": cost_by_arm(receipts),
                "formal_unlocked": False, "project_complete": False}
    expected = preflight_data["expected_calls"]
    if replay:
        frozen = load(RESULTS / f"{TRACK}.json")
        if len(receipts) != expected or any(digest(frozen[k]) != digest(v) for k, v in analysis.items()):
            raise ValueError("Unsealed result or changed replay")
        save(REPLAY, {"verified_packets": expected, "new_reader_calls": 0})
        controller_receipt("BATCH_COMPLETE", [REPLAY])
    else:
        study.finish(expected, analysis)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-blind", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.prepare_blind:
        prepare_blind()
    elif args.preflight:
        preflight()
    else:
        run(replay=args.replay)
