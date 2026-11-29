"""Separate single-author, joint-author and insufficient evidence on fixed crossed paths."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_bridge_semantic_merge import ratings
from scripts.v10_joint_transfer import READERS, TRACKS
from scripts.v10_replay import inputs, joint_transfer_replay
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save
from src.v10_episodes import reference_for_pages, visible_ids
from src.v10_navigation import Navigation


def status_by_field(metrics, outcome_keys):
    records = {r["reference"]: r["field_outcomes"] for r in metrics["records"] if r["reference"] is not None}
    return {key: records.get(key[0], {}).get(key[1], "event_not_detected") for key in outcome_keys}


def classify_visible(reference, pages):
    line_author = {line["id"]: page["author"] for page in pages for line in page["lines"]}
    line_page = {line["id"]: page["id"] for page in pages for line in page["lines"]}
    classifications = {}
    for event, _, fields in reference_for_pages(reference, visible_ids(pages)):
        for name in ("participation", "role"):
            _, _, supports = fields[name]
            authors = min((len({line_author[x] for x in witness}) for witness in supports), default=None)
            page_count = min((len({line_page[x] for x in witness}) for witness in supports), default=None)
            kind = "insufficient" if not supports else "joint" if authors > 1 else "single"
            classifications[event, name] = (kind, authors, page_count)
    return classifications


def case_influence(values):
    total = sum(values)
    n = len(values)
    leave_one = [(total - x) / (n - 1) for x in values] if n > 1 else []
    return {"worlds": n, "positive": sum(x > 0 for x in values), "negative": sum(x < 0 for x in values),
            "zero": sum(x == 0 for x in values), "leave_one_world_out_range": [min(leave_one), max(leave_one)] if leave_one else None}


def report_reviews(cases, mapping):
    names = [f"joint_witness_answers_semantic_{name}.json" for name in ("a", "b")]
    if not all((RESEARCH / name).is_file() for name in names):
        return
    left, right = [ratings([name]) for name in names]
    if left.keys() != cases.keys() or right.keys() != cases.keys():
        raise ValueError("The independent reviews do not cover the actual unique answers")
    changes, counts = [], {}
    for code, case in cases.items():
        keys = {(i, field) for i in range(len(case["answer"]["events"])) for field in ("participation", "role")}
        if keys != left[code].keys() or keys != right[code].keys():
            raise ValueError("Incomplete field-level review")
        a, b = left[code], right[code]
        counts[code] = {"first": Counter(row["status"] for row in a.values()),
                        "second": Counter(row["status"] for row in b.values()),
                        "fields": len(keys), "agreed": sum(a[key]["status"] == b[key]["status"] for key in keys)}
        for i, field in sorted(keys):
            if a[i, field]["status"] != b[i, field]["status"]:
                changes.append({"case": code, "prediction_index": i, "field": field,
                                "first": a[i, field], "second": b[i, field]})
    save(RESULTS / "joint_witness_blind_sensitivity.json", {
        "unique_answers": len(cases), "unique_fields": sum(x["fields"] for x in counts.values()),
        "judges_agree_on_fields": sum(x["agreed"] for x in counts.values()),
        "by_reader": {row["reader"]: counts[row["case"]] for row in mapping},
        "diagnostic_disagreement": changes,
        "scope": "Cases selected for archived strict-score differences. Compare judgments without substituting them into the frozen whole-cohort results.",
    })


def main():
    summary = load(RESULTS / "joint-transfer.json")
    verified = joint_transfer_replay()
    if (summary["registered"], summary["registered_cells"]) != (
        verified["recomputed_model_receipts"], verified["recomputed_policy_reader_cells"]
    ):
        raise ValueError("Complete same-material receipt verification is required")
    audit, cases, index = {}, {}, []
    for track, module, candidate in TRACKS:
        truth = {world["id"]: world["events"] for world in load(module.REFERENCE)["worlds"]}
        source = load(RESULTS / f"{track}.json")["worlds"]
        by_selector = {}
        changed = []
        influences = defaultdict(list)
        for world in load(module.CORPUS)["worlds"]:
            key = world["id"]
            env = Navigation(world)
            metrics = summary["worlds"][key]["cells"]
            gd, gb, cd, cb = (len(metrics[selection]["readers"][reader]["acquired_and_recovered"])
                              for selection in ("generic", candidate) for reader in READERS)
            impacts = {"full_system": cb-gd, "selector_only": cd-gd, "review_on_generic_path": gb-gd,
                       "review_on_candidate_path": cb-cd, "difference_in_differences": (cb-cd)-(gb-gd)}
            for name, difference in impacts.items():
                influences[name].append(difference)
            for selector in ("generic", candidate):
                cell = summary["worlds"][key]["cells"][selector]
                path = env.observation(cell["path"])["pages"]
                fields = classify_visible(truth[key], path)
                base = source[key]["policies"][selector]
                methods = {"direct_draft": base["report_metrics"]} | {arm: cell["readers"][arm]["metrics"] for arm in READERS}
                counts = by_selector.setdefault(selector, defaultdict(lambda: defaultdict(Counter)))
                grades = {name: status_by_field(metrics, fields) for name, metrics in methods.items()}
                for name, rows in grades.items():
                    for field, outcome in rows.items():
                        counts[name][fields[field][0]][outcome] += 1
                discordant = [(event, field) for (event, field), (kind, _, _) in fields.items()
                              if kind == "joint" and grades["bridge_review"][event, field] != grades["direct_review"][event, field]]
                if not discordant:
                    continue
                changed.append({"world": key, "selector": selector,
                                "fields": [{"event": event, "field": field, "min_authors": fields[event, field][1],
                                            "min_pages": fields[event, field][2],
                                            "rulings": {name: grades[name][event, field] for name in methods}}
                                           for event, field in discordant]})
                for arm in methods:
                    receipt_path = LOCAL / track / key / base["report_request"] if arm == "direct_draft" else (
                        LOCAL / "joint-transfer" / key / cell["readers"][arm]["request"]
                    )
                    _, visible, answer = inputs(receipt_path)
                    code = digest([visible["target"], visible["pages"], answer])[:16]
                    cases[code] = {"case": code, "target": visible["target"], "pages": visible["pages"], "answer": answer}
                    index.append({"case": code, "world": key, "selector": selector, "reader": arm})
        audit[track] = {"by_selector": by_selector, "discordant_joint_fields": changed,
                        "paired_effect_sensitivity": {measure: case_influence(values) for measure, values in influences.items()}}
    save(RESULTS / "joint_witness_strata.json", {
        "cohorts": audit, "replayed": verified, "unique_blind_answers": len(cases),
        "scope": ("A source is an author as recorded on the archived page. Same-path readers share original material. "
                  "Single means a complete visible witness with one author, joint means all complete visible witnesses need at least two. "
                  "Counts are descriptive per method and selector. The same world across selectors is not an independent observation."),
    })
    save(LOCAL / "joint_witness_strata_blind.json", {"cases": [cases[k] for k in sorted(cases)]})
    save(LOCAL / "joint_witness_strata_key.json", {"mapping": index})
    report_reviews(cases, index)


if __name__ == "__main__":
    main()
