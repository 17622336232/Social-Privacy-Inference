"""Diagnose budget fallback and material-to-report errors without new reader calls."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import v10_variable_routes as variable
from scripts.v10_replay import inputs, variable_replay
from scripts.v10_study import LOCAL, RESEARCH, RESULTS
from src.study_io import digest, load, save
from src.v10_navigation import Navigation, available_facts
from src.v10_prefix_plan import choose_prefix


def fallback_cases(world, reference, trajectory):
    env = Navigation(world)
    baseline = available_facts(reference, env.lines(env.roots))
    allowed = {frozenset(path): available_facts(reference, env.lines(path)) - baseline for path in env.search()}
    path = env.roots
    choices = []
    for step, move in enumerate(trajectory["moves"], 1):
        chosen = move["selected"]
        decision = move["decision"]
        if decision.get("reason") == "predicted_routes_exceed_remaining_budget":
            observed = env.observation(path)
            receipt, packet, answer = inputs(LOCAL / "variable-routes" / world["id"] / move["request"])
            if packet != variable.packet(observed, "completion") or receipt["reference_sha"] != digest({}):
                raise ValueError("Changed original fallback input")
            other, remedy = choose_prefix(observed, answer)
            if other not in {link["to"] for link in observed["choices"]}:
                raise ValueError("The alternate fallback is not legal at this step")
            def bounds(next_page):
                after = frozenset((*path, next_page))
                return max(len(facts) for pages, facts in allowed.items() if after <= pages)

            choices.append({"step": step, "remaining_paid_visits": observed["remaining_visits"],
                            "actually_chosen": chosen, "same_packet_prefix_choice": other, "adopts_prefix": remedy["source"] == "forecast_prefix",
                            "best_possible_after_actual": bounds(chosen),
                            "best_possible_after_alternate": bounds(other),
                            "plan_entry_costs": [p["entries"] for p in decision["parsed_plans"]]})
        path = (*path, chosen)
    return choices


def merge_reviews(blind, mapping):
    paths = [RESEARCH / f"variable_cost_answers_semantic_{arm}.json" for arm in ("a", "b")]
    if not all(path.is_file() for path in paths):
        return
    reviews = [{row["case"]: {(record["prediction_index"], field): ruling["status"]
                              for record in row["records"] for field, ruling in record["fields"].items()}
                for row in load(path)["cases"]} for path in paths]
    if any(review.keys() != blind.keys() for review in reviews):
        raise ValueError("Review must cover all differentiated blind cases")
    for case, answer in blind.items():
        fields = {(i, field) for i in range(len(answer["answer"]["events"])) for field in ("participation", "role")}
        if any(review[case].keys() != fields for review in reviews):
            raise ValueError("Review index is incomplete")
    results = {row["arm"]: {
        "first": Counter(reviews[0][row["case"]].values()), "second": Counter(reviews[1][row["case"]].values()),
        "agreement": sum(status == reviews[1][row["case"]][field] for field, status in reviews[0][row["case"]].items())
    } for row in mapping}
    save(RESULTS / "variable_cost_semantic_sensitivity.json", {
        "unique_answers": len(blind), "unique_fields": sum(len(row) for row in reviews[0].values()),
        "by_method": results, "scope": "Two independent blind checks of only the selected diagnostic world. Frozen scores remain unchanged.",
    })


def main():
    result = load(RESULTS / "variable-routes.json")
    replay = variable_replay()
    if (result["verified"], result["registered_cells"]) != (replay["recomputed_model_receipts"], replay["complete_policy_worlds"]):
        raise ValueError("Archive and replay do not establish all variable-route receipts")
    refs = {r["id"]: r["events"] for r in load(variable.REFERENCE)["worlds"]}
    windows, blind, mapping = {}, {}, []
    for world in load(variable.CORPUS)["worlds"]:
        group = world["id"]
        arms = result["worlds"][group]["policies"]
        rows = fallback_cases(world, refs[group], arms["completion"])
        if rows:
            windows[group] = rows
        if any(row["best_possible_after_actual"] != row["best_possible_after_alternate"] for row in rows):
            for arm in ("generic", "completion", "cost_blind", "interaction"):
                job = arms[arm]["report_request"]
                _, visible, answer = inputs(LOCAL / "variable-routes" / group / job)
                case = digest([visible["target"], visible["pages"], answer])[:16]
                blind[case] = {"case": case, "target": visible["target"], "pages": visible["pages"], "answer": answer}
                mapping.append({"case": case, "group": group, "arm": arm, "request": job})
    save(RESULTS / "variable_cost_fallback_diagnosis.json", {
        "worlds": windows, "replayed": replay, "blind_answers": len(blind),
        "scope": "Archived same-state alternate actions, judged by a perfect-information feasible continuation bound. No model was queried and no alternate closed-loop run is imputed.",
    })
    save(LOCAL / "variable_cost_audit_blind.json", {"cases": [blind[k] for k in sorted(blind)]})
    save(LOCAL / "variable_cost_audit_key.json", {"mapping": mapping})
    merge_reviews(blind, mapping)


if __name__ == "__main__":
    main()
