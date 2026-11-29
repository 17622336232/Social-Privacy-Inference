"""Development study cases and analysis, shared by execution and offline replay."""

from collections import defaultdict
import hashlib

from scripts.v9_followup import ROOT, cost_by_arm, grouped, _paired
from src.study_io import digest, load
from src.v8_evaluation import prf


def source(study):
    from src.v9_source_intervention import ARMS, score_response, source_jobs, summarize_paired

    tasks = list(source_jobs())
    study.seal(tasks, [ROOT / "src/v9_source_intervention.py", ROOT / "scripts/v9_followup_tracks.py"])
    families = {}

    for _, packet, truth in tasks:
        group, arm = truth["group"], truth["arm"]
        families[group] = truth["family"]

        def evaluate(answer):
            try:
                return score_response(answer, truth) | {"format_invalid": False}
            except (TypeError, ValueError):
                blank = {"answers": [{"id": key, "value": None, "evidence": []} for key in truth["targets"]]}
                return score_response(blank, truth) | {"format_invalid": True}

        study.read(group, arm, packet, truth, evaluate)
    cells = grouped(study.receipts)
    complete = [row for row in cells.values() if set(row) == set(ARMS)]
    intervals = {}
    for name in ("joint_recall", "fixed_recall", "fixed_f1", "unsupported_assertions"):
        intervals[name] = {
            "interaction": _paired([row["11"][name] - row["10"][name] - row["01"][name] + row["00"][name]
                                    for row in complete]),
            "full_minus_neutral": _paired([row["11"][name] - row["N"][name] for row in complete]),
            "redundant_minus_neutral": _paired([row["00"][name] - row["N"][name] for row in complete]),
        }
    study.finish(len(tasks), summarize_paired(cells) | {"panel_intervals": intervals,
        "format_invalid_packets": sum(row["metrics"]["format_invalid"] for row in study.receipts),
        "by_style": {family: summarize_paired({k: v for k, v in cells.items() if families[k] == family})
                     for family in sorted(set(families.values()))},
        "resource": cost_by_arm(study.receipts),
        "design_limit": "One author, two writing styles, fixed questions and constructed support; development only."})


def event(study):
    from src.v9_event_intervention import FIRST_ARMS, FINAL_ARMS, first_pass_packets, review_packets, score_answer

    material = ROOT / "research/trace_v9/c2_interface_pilot.json"
    groups = load(material)["groups"]
    study.seal(groups, [material, ROOT / "src/v9_event_intervention.py", ROOT / "src/v9_witnesses.py",
                        ROOT / "scripts/v9_followup_tracks.py"])
    per_group = {}
    for panel in groups:
        group, docs, truth = panel["id"], panel["documents"], panel["reference"]
        prior = {}
        preliminary = first_pass_packets(docs)
        first_order = FIRST_ARMS if int(group[0], 16) % 2 else FIRST_ARMS[::-1]
        for arm in first_order:
            packet = preliminary[arm]
            row, answer = study.read(group, arm, packet, truth if arm == "direct_draft" else {},
                                     lambda result: score_answer(result, docs, truth) if arm == "direct_draft" else {},
                                     retain_answer=True)
            if row is not None:
                prior[arm] = answer
        packets, provenance = review_packets(docs, prior)
        order = sorted(FINAL_ARMS, key=lambda arm: hashlib.sha256(f"c2-review/{group}/{arm}".encode()).digest())
        for arm in order:
            if arm not in packets:
                continue
            packet = packets[arm]
            study.read(group, arm, packet, {"reference": truth, "provenance": provenance[arm]},
                       lambda answer: score_answer(answer, docs, truth, packet=packet), retain_answer=True)
        per_group[group] = {"family": panel["family"], "mechanism": panel["mechanism"],
                            "reference_role_rows": len(panel["role_reference"]), "documents_sha": digest(docs)}
    cells = grouped(study.receipts)
    stats = {}
    for arm in (*FINAL_ARMS, "direct_draft"):
        rows = [row[arm] for row in cells.values() if arm in row]
        stats[arm] = {
            "groups": len(rows),
            "micro_four_field_record": prf(*(sum(row["records"][key] for row in rows) for key in ("tp", "fp", "fn"))),
            "field_counts": {field: prf(*(sum(row["fields"][field][key] for row in rows)
                                         for key in ("tp", "fp", "fn")))
                             for field in ("title", "time", "venue", "state")},
            "unsupported_fields": sum(row["assertions_without_correct_field_witness"] for row in rows),
            "invalid_envelopes": sum(row["format"]["envelope_invalid"] for row in rows),
            "invalid_rows": sum(row["format"]["invalid_records"] for row in rows),
            "retained_institutional_role_observations": sum(len(event["roles"]) for row in rows
                                                            for event in row["role_observations"]),
        }
    contrasts = {}
    for names in (("F11_raw", "direct_review"), ("F11_raw", "F00_raw"), ("F11", "F00"), ("direct_review", "direct_draft")):
        vals = []
        for row in cells.values():
            if all(name in row for name in names):
                a, b = (row[name]["records"]["f1"] for name in names)
                if a is not None or b is not None:
                    vals.append((a or 0) - (b or 0))
        contrasts[f"{names[0]}_minus_{names[1]}"] = _paired(vals)
    interaction = []
    factorial = ("F11", "F10", "F01", "F00")
    for row in cells.values():
        if all(arm in row for arm in factorial):
            vals = [row[arm]["records"]["f1"] for arm in factorial]
            if any(val is not None for val in vals):
                a, b, c, d = (val or 0 for val in vals)
                interaction.append(a - b - c + d)
    contrasts["field_evidence_by_version_interaction"] = _paired(interaction)
    # Public aggregate keeps no individual role annotations or raw evidence.
    study.finish(len(groups) * (len(FIRST_ARMS) + len(FINAL_ARMS)), {"groups": per_group, "by_arm": stats,
        "contrasts": contrasts, "resource": cost_by_arm(study.receipts),
        "design_limit": "Three fresh panels from one independent author. Constructor references. Four-field F1 excludes roles."})


def run(study):
    (source if study.track == "source" else event)(study)
