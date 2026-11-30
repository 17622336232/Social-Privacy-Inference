"""Frozen development comparisons on fixed, fictional public-event materials."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import fcntl
from pathlib import Path
import random

from profile_lab.evaluation.fresh_transfer import BUDGET
from profile_lab.methods.engine import direct
from profile_lab.methods.joint import ID, factor
from profile_lab.navigation import OBSERVED, PublicGraph, Session, digest
from profile_lab.reader import LEGACY_MODEL, ReaderBlocked, SubscriptionReader
from profile_lab.research import frozen_json
from src.joint_model import Joint, link, role
from src.study_io import load


EVENT_FORMAT = """Return {events:[{name,date,venue,evidence:{occurrence:[{source_id,quote}],
name:[{source_id,quote}],date:[{source_id,quote}],venue:[{source_id,quote}]}}],
uncertain:[{description,evidence:[{source_id,quote}]}]}. Use ISO dates and null for unestablished fields.
Evidence must quote contiguous original text exactly and cite its source identifier. Where an inference
requires several sources, cite all necessary passages. Use the materials task as the annotation scope.
For affected cases keep distinct occurrences distinct. Enter only supported occurrences as events."""
DIRECT = "Independently reconstruct public events from the supplied fictional documents.\n" + EVENT_FORMAT
SELF_REVIEW = """Review the first report using the same visible documents. Check completeness, factual
accuracy, exact source support, dates, similar names, and whether plans really occurred. Preserve all
correct material and return the resulting full report, including uncertainty.\n""" + EVENT_FORMAT
LOCAL_REVIEW = """Review the first report against the supplied documents. Find concrete, local errors
or omissions. Check whether each occurrence is established, whether the document date is different
from the event date, whether names refer to the same session, and whether a linked schedule is truly
corroborated. Keep every unaffected record and every unaffected field. Work from the visible sources.
Return {changes:[...]}. Add with {operation:"add",after:EVENT,reason}; correct with
{operation:"correct",record_id,after:EVENT,reason}; withdraw only when evidence contradicts the
reported occurrence or identity, with {operation:"withdraw",record_id,evidence:[{source_id,quote}],reason}.
For a duplicate cite why the other record describes the same occurrence and identify that other record.
Use each affected record id at most once. Return an empty changes list when no edit is needed.
A correction must supply event-specific evidence for each changed field. The requested format for EVENT
is below; return proposals only.\n""" + EVENT_FORMAT
JOINT_EVENTS = """Reconstruct the public events and also extract visible semantic factors for a
joint event solver. Use no people or aliases. Each proposed events row also has anchor (mention id).
Add mentions:[{id,evidence:[{source_id,quote}]}], including competing occurrences, and
sources:[{evidence:[{source_id,quote}],readings:[[TERM,...],...]}]. Each source stands for one original
claim and its explicit derivatives. Alternative readings of the same origin go inside that source.
TERM is {kind:"same",mentions:[id1,id2],scores:{yes:N,no:N}} or
{kind:"role",person:"public_occurrence",mention:id,scores:{present:N,absent:N,unknown:N}}.
Use integer scores -2 through 2. Here present means the event took place, absent means explicit
non-occurrence, and unknown means the document does not resolve it. Plans and reprints do not support
present. Only use visible evidence. Avoid repeated votes for the same text and ensure each anchor
exists in mentions.\n""" + EVENT_FORMAT
LOCAL_EVIDENCE_CHAIN = """Before deciding no edits are needed, separately test unsupported identity and missing
fields. A release that explicitly confirms the unique item in a prior schedule can jointly support its
venue only if the confirmation also supports that the venue remained the same; cite the schedule and
the confirmation and explain the link. Same-name prior editions and stale schedules are insufficient.
If no name can be established, leave independently supported partial details as uncertainty.
Fix real omissions even when the rest of the report is correct.\n"""

EVENT_FIELDS = ("name", "date", "venue")


def event_rows(report, field):
    items = report.get(field, [])
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def exact_spans(items, sources):
    if not isinstance(items, list) or not items:
        return False
    return all(isinstance(item, dict) and isinstance(item.get("source_id"), str)
               and isinstance(item.get("quote"), str) and item["quote"].strip()
               and item["quote"] in sources.get(item["source_id"], "") for item in items)


def with_record_ids(report):
    return {**report, "events": [{**event, "record_id": f"E{i:02d}"}
                                 for i, event in enumerate(event_rows(report, "events"), 1)]}


def apply_local_changes(parent, response, sources, *, preserve=False):
    """Check references and keep a ledger of every proposal, including rejected proposals."""
    records = {event["record_id"]: event for event in event_rows(parent, "events")}
    original_ids = set(records)
    touched = set()
    ledger = []
    proposals = response.get("changes", [])
    for index, row in enumerate(proposals if isinstance(proposals, list) else [proposals], 1):
        rejection = "invalid_proposal"
        if isinstance(row, dict) and isinstance(row.get("reason"), str) and row["reason"].strip():
            operation = row.get("operation")
            record_id = row.get("record_id")
            owned = isinstance(record_id, str) and record_id in original_ids and record_id not in touched
            after = row.get("after")
            if operation == "withdraw" and owned and exact_spans(row.get("evidence"), sources):
                del records[record_id]
                touched.add(record_id)
                rejection = None
            if (operation == "add" or (operation == "correct" and owned)) and isinstance(after, dict):
                evidence = after.get("evidence")
                before = records.get(record_id, {}) if owned else {}
                after = dict(after)
                changed = [field for field in EVENT_FIELDS if after.get(field) != before.get(field)]
                text_fields = all(after.get(field) is None or isinstance(after[field], str) for field in EVENT_FIELDS)
                if (changed and text_fields and isinstance(evidence, dict) and exact_spans(evidence.get("occurrence"), sources)
                        and all(exact_spans(evidence.get(field), sources) for field in changed)
                        and (not preserve or after.get("name"))):
                    if preserve:
                        before_evidence = before.get("evidence")
                        evidence = dict(evidence)
                        if isinstance(before_evidence, dict):
                            for field in set(EVENT_FIELDS) - set(changed):
                                if field in before_evidence:
                                    evidence[field] = before_evidence[field]
                        after["evidence"] = evidence
                    key = f"A{index:02d}" if operation == "add" else record_id
                    records[key] = {**after, "record_id": key}
                    touched.add(key)
                    rejection = None
                else:
                    rejection = "missing_exact_field_support_or_no_change"
        ledger.append({"proposal": row, "decision": "applied" if rejection is None else "rejected",
                       "reason_code": rejection})
    return {**parent, "events": list(records.values())}, ledger


def merge_duplicate_unknowns(report):
    """Move no supported field, only collapse anonymous empty rows already represented as notes."""
    retained, changes = [], []
    notes = event_rows(report, "uncertain")
    for row in event_rows(report, "events"):
        if any(row.get(field) is not None for field in EVENT_FIELDS):
            retained.append(row)
            continue
        evidence = row.get("evidence")
        cites = evidence.get("occurrence") if isinstance(evidence, dict) else None
        cites = cites if isinstance(cites, list) else []
        duplicate = next((i for i, note in enumerate(notes) if cites and isinstance(note.get("evidence"), list)
                          and all(cite in note["evidence"] for cite in cites)), None)
        if duplicate is None:
            retained.append(row)
        else:
            changes.append({"operation": "collapse_identical_unknown", "before": row, "uncertainty_index": duplicate})
    return {**report, "events": retained}, changes


def reader(private, effort="max", max_calls=1):
    active = SubscriptionReader(private / "requests", model=LEGACY_MODEL, effort=effort,
                                timeout=240, max_calls=max_calls,
                                cancelled=lambda: (private / "terra_screen_v1" / "USER_PAUSED").is_file())
    if active.availability()["state"] != "catalog_verified":
        raise ReaderBlocked(f"{active.label} has no verified subscription configuration")
    return active


def run_batch(folder, name, plans, task, workers):
    """Keep each finished unit and report recoverable failures without resending its request."""
    def process(plan):
        case = plan["id"]
        if not ID.fullmatch(case):
            raise ValueError("Invalid development case identifier")
        path = folder / name / f"{case}.json"
        key = digest(plan)
        lock_path = folder / "locks" / name / f"{case}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                result = load(path)
                if result["plan_sha"] != key:
                    raise ValueError(f"Frozen {name} inputs changed for {case}")
                return result
            try:
                result = {"id": case, "plan_sha": key, **task(plan)}
            except ReaderBlocked as error:
                return {"id": case, "state": "RESOURCE_BLOCKED", "message": str(error)}
            frozen_json(path, result)
            return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(process, plans))


def profile_baseline(private, root, workers):
    old = load(private / "current_study" / "v4_transfer_registration.json")
    graph = PublicGraph(load(private / "profile_signal_dev_v4" / "public.json"))
    if graph.hash != old["graph_sha"]:
        raise ValueError("Historical frozen profile graph was modified")
    plans = [{"id": row["group"], "target": row["target"], "pages": row["pages"], "graph_sha": graph.hash}
             for row in old["plans"]]
    frozen_json(root / "profile_baseline_plan.json", {"scope": "seen development routes only", "plans": plans,
                "model": LEGACY_MODEL, "effort": "max", "formal_confirmation": "locked"})

    def measure(plan):
        session = Session(graph, plan["target"], BUDGET, protocol=OBSERVED)
        if session.pages[0]["id"] != plan["pages"][0]:
            raise ValueError("Route must start at its target profile")
        for page in plan["pages"][1:]:
            session.read(page)
        active = reader(private)
        outcome = direct(session, active)
        return {"report": outcome, "visible_sha": digest(session.pages), "cost": active.cost()}

    return run_batch(root, "profile_baseline", plans, measure, workers)


def calibration_blind(private, root):
    plans = load(root / "profile_baseline_plan.json")["plans"]
    graph = PublicGraph(load(private / "profile_signal_dev_v4" / "public.json"))
    packets, mapping = {}, {}
    random.Random(20261203).shuffle(plans)
    for index, plan in enumerate(plans, 1):
        case = f"C{index:02d}"
        session = Session(graph, plan["target"], BUDGET, protocol=OBSERVED)
        for page in plan["pages"][1:]:
            session.read(page)
        result = load(root / "profile_baseline" / f"{plan['id']}.json")
        if digest(session.pages) != result["visible_sha"]:
            raise ValueError("Profile calibration route changed")
        reports = result["report"]
        packets[case] = {"target": plan["target"], "seen_records": list(session.seen_records().values()),
                         "visible_profiles": [page["user"] for page in session.pages if "user" in page],
                         "assertions": [{"panel": name, "claim": row}
                                        for name in ("attributes", "interests", "experiences")
                                        for row in reports[name] if row["status"] in ("supported", "corrected")]}
        mapping[case] = plan["id"]
    frozen_json(root / "calibration_blind_packet.json", {"cases": packets})
    frozen_json(root / "calibration_blind_mapping.json", {"cases": mapping, "packet_sha": digest(packets)})
    return len(packets)


def event_data(root):
    return root.parent / "anonymous_transfer" if root.name == "event_transfer" else root / "anonymous_events"


def event_plans(root):
    packet = load(event_data(root) / "model_visible.json")
    return [{"id": group["id"], "packet": {"scope": packet["scope"], "task": packet["task"],
                                           "sources": group["sources"]}}
            for group in packet["groups"]]


def event_baseline(private, root, workers):
    plans = event_plans(root)
    frozen_json(root / "event_baseline_plan.json", {"plans": plans, "prompt_sha": digest(DIRECT),
                "model": LEGACY_MODEL, "effort": "max", "formal_confirmation": "locked"})

    def measure(plan):
        active = reader(private)
        raw = active.ask("anonymous_events_direct_v1", DIRECT, plan["packet"])
        return {"report": raw, "cost": active.cost()}

    return run_batch(root, "event_baseline", plans, measure, workers)


def event_review(private, root, workers):
    baselines = {p.stem: load(p) for p in (root / "event_baseline").glob("*.json")}
    plans = event_plans(root)
    if set(baselines) != {plan["id"] for plan in plans}:
        raise ReaderBlocked("Complete the frozen direct baseline before the paired event review")
    plans = [{**plan, "frozen_direct": with_record_ids(baselines[plan["id"]]["report"])} for plan in plans]
    transfer = root.name == "event_transfer"
    local = LOCAL_EVIDENCE_CHAIN + LOCAL_REVIEW if transfer else LOCAL_REVIEW
    frozen_json(root / "event_review_plan.json", {"plans": plans,
                "review_prompt_sha": digest([SELF_REVIEW, local]), "budget": "one extra Max call per arm",
                **({"local_projection": "stable fields and duplicate unknown consolidation"} if transfer else {}),
                "semantic_validity": "independent blinded evaluation separate from exact-quote validation",
                "formal_confirmation": "locked"})

    def measure(plan):
        output = {}
        for arm, prompt in (("gpt_self_review", SELF_REVIEW), ("local_residual", local)):
            active = reader(private)
            raw = active.ask(f"anonymous_events_{arm}_v1", prompt,
                             {**plan["packet"], "first_report": plan["frozen_direct"]})
            report, ledger = raw, []
            if arm == "local_residual":
                sources = {row["id"]: row["text"] for row in plan["packet"]["sources"]}
                report, ledger = apply_local_changes(plan["frozen_direct"], raw, sources, preserve=transfer)
            mechanical = []
            if arm == "local_residual" and transfer:
                report, mechanical = merge_duplicate_unknowns(report)
            output[arm] = {"report": report, "changes": ledger, "cost": active.cost(),
                           **({"mechanical_changes": mechanical} if transfer else {})}
        return {"arms": output}

    return run_batch(root, "event_review", plans, measure, workers)


def anonymous_joint(raw, source_text, *, span_grouping=False):
    """Project both legacy policies from the same adapted public-occurrence factors."""
    subject = "public_occurrence"
    mentions = {}
    seen_spans = set()
    for row in event_rows(raw, "mentions"):
        key, cites = row.get("id"), row.get("evidence")
        if not isinstance(key, str) or not ID.fullmatch(key) or not exact_spans(cites, source_text):
            continue
        signature = (cites[0]["source_id"], cites[0]["quote"])
        if key in mentions or signature in seen_spans:
            continue
        seen_spans.add(signature)
        mentions[key] = {"id": key}
    atoms, units = [], []
    used = set()
    invalid = 0
    for row in event_rows(raw, "sources"):
        cites = row.get("evidence")
        if not exact_spans(cites, source_text):
            invalid += 1
            continue
        identifiers = {cite["source_id"] for cite in cites}
        if not span_grouping and identifiers & used:
            invalid += 1
            continue
        try:
            hypotheses = [[factor(term, mentions, {}, {subject})[0] for term in reading]
                          for reading in row["readings"]]
            if not hypotheses or any(not hypothesis for hypothesis in hypotheses):
                raise ValueError("Empty local reading")
        except (KeyError, TypeError, ValueError):
            invalid += 1
            continue
        if span_grouping:
            spans = set()
            for cite in cites:
                source, quote = cite["source_id"], cite["quote"]
                start = source_text[source].index(quote)
                spans.add((source, start, start + len(quote)))
            overlaps = [unit for unit in units if any(left[0] == right[0] and left[1] < right[2] and right[1] < left[2]
                        for left in unit["spans"] for right in spans)]
            for unit in overlaps:
                units.remove(unit)
                spans.update(unit["spans"])
                hypotheses.extend(unit["readings"])
            units.append({"spans": spans, "readings": hypotheses})
        else:
            used.update(identifiers)
            atoms.append({"source": digest(sorted(identifiers))[:16], "readings": hypotheses})
    if span_grouping:
        atoms = [{"source": digest(sorted(unit["spans"]))[:16], "readings": list({digest(h): h for h in unit["readings"]}.values())}
                 for unit in units]
    predicted = event_rows(raw, "events")
    if not mentions or not atoms or len(mentions) > 24:
        blank = {"events": [], "uncertain": event_rows(raw, "uncertain")}
        return {"j1": blank, "rj": blank}, {"state": "no_valid_component", "invalid_factors": invalid}

    def supporting(variable, value):
        return [atom["source"] for atom in atoms if any(
            term["var"] == variable and term["scores"][value] > 0
            for reading in atom["readings"] for term in reading)]

    try:
        solver = Joint(sorted(mentions), [subject], {}, atoms)
    except ValueError:
        blank = {"events": [], "uncertain": event_rows(raw, "uncertain")}
        return {"j1": blank, "rj": blank}, {"state": "solver_rejected", "atoms": len(atoms), "invalid_factors": invalid}
    optimum = solver.solve(seconds=0.2)
    decisions = []
    projected = {name: [] for name in ("j1", "rj")}
    for event in predicted:
        anchor = event.get("anchor")
        if not isinstance(anchor, str) or anchor not in mentions:
            decisions.append({"anchor": None, "j1": False, "rj": False})
            continue
        query = role(subject, anchor)
        witnesses = supporting(query, "present")
        global_vote = bool(witnesses) and (optimum["solution"] or {}).get(query) == "present"
        robust = solver.assess(query, "present", witnesses, delta=1, seconds=0.2)
        decisions.append({"anchor": anchor, "j1": global_vote, "rj": robust["asserted"], "robust": robust})
        for arm, accept in (("j1", global_vote), ("rj", robust["asserted"])):
            if not accept:
                continue
            grouped = False
            for prior in projected[arm]:
                if prior["anchor"] == anchor:
                    grouped = True
                    break
                same = link(prior["anchor"], anchor)
                if arm == "j1":
                    grouped = (optimum["solution"] or {}).get(same) == "yes"
                else:
                    grouped = solver.assess(same, "yes", supporting(same, "yes"), delta=1, seconds=0.2)["asserted"]
                if grouped:
                    break
            if not grouped:
                projected[arm].append(event)
    return {arm: {"events": rows, "uncertain": event_rows(raw, "uncertain")}
            for arm, rows in projected.items()}, {"invalid_factors": invalid, "atoms": len(atoms), "globally_optimal": optimum,
                                                  "decisions": decisions}


def event_joint(private, root, workers):
    plans = event_plans(root)
    frozen_json(root / "event_joint_plan.json", {"plans": plans, "prompt_sha": digest(JOINT_EVENTS),
                "scope": "existing J1/RJ solver with public-occurrence factors only",
                "formal_confirmation": "locked"})

    def measure(plan):
        active = reader(private)
        raw = active.ask("anonymous_events_joint_projection_v1", JOINT_EVENTS, plan["packet"])
        texts = {row["id"]: row["text"] for row in plan["packet"]["sources"]}
        projection, details = anonymous_joint(raw, texts)
        return {"report_before_projection": raw, "arms": projection, "decisions": details, "cost": active.cost()}

    return run_batch(root, "event_joint", plans, measure, workers)


def replay_joint(root):
    rows = []
    for plan in event_plans(root):
        case = plan["id"]
        raw = load(root / "event_joint" / f"{case}.json")["report_before_projection"]
        src = {row["id"]: row["text"] for row in plan["packet"]["sources"]}
        projection, details = anonymous_joint(raw, src, span_grouping=True)
        path = root / "event_joint_span_replay" / f"{case}.json"
        item = {"id": case, "raw_sha": digest(raw), "arms": projection, "decisions": details}
        if path.is_file():
            stored = load(path)
            if stored["raw_sha"] != item["raw_sha"] or stored["arms"] != item["arms"]:
                raise ValueError("Rerun of span-grouped projection differs from its frozen result")
        else:
            frozen_json(path, item)
        rows.append(item)
    return rows


def blind_events(root):
    rows = []
    for plan in event_plans(root):
        case = plan["id"]
        baseline = load(root / "event_baseline" / f"{case}.json")
        compared = load(root / "event_review" / f"{case}.json")
        outcomes = {"direct": baseline, **compared["arms"]}
        if root.name != "event_transfer":
            joint = load(root / "event_joint" / f"{case}.json")
            outcomes.update(joint_extraction={"report": joint["report_before_projection"]},
                            **{arm: {"report": report} for arm, report in joint["arms"].items()})
        by_report = {}
        for arm, outcome in outcomes.items():
            raw = outcome["report"]
            entries = [{k: v for k, v in row.items() if k in (*EVENT_FIELDS, "evidence")}
                       for row in event_rows(raw, "events")]
            uncertain = [{k: v for k, v in row.items() if k in ("description", "evidence")}
                         for row in event_rows(raw, "uncertain")]
            report = {"events": entries, "uncertain": uncertain}
            key = digest(report)
            if key not in by_report:
                by_report[key] = {"case": case, "arms": [], "packet": plan["packet"], "report": report}
            by_report[key]["arms"].append(arm)
        rows.extend(by_report.values())
    random.Random(20261130).shuffle(rows)
    packet = {f"A{i:02d}": {k: row[k] for k in ("packet", "report")} for i, row in enumerate(rows, 1)}
    frozen_json(root / "event_blind_packet.json", {"cases": packet})
    frozen_json(root / "event_blind_mapping.json", {"packet_sha": digest(packet), "cases": {
        f"A{i:02d}": {k: row[k] for k in ("case", "arms")} for i, row in enumerate(rows, 1)}})
    return len(rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("profiles", "calibration-blind", "events", "event-review", "event-joint", "event-blind", "joint-span-replay"))
    parser.add_argument("--private", type=Path, default=Path("artifacts/local/profile_lab"))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--transfer", action="store_true", help="Independent development transfer, not formal testing")
    args = parser.parse_args()
    if args.workers not in (1, 2, 3):
        parser.error("choose one to three workers")
    root = args.private / "terra_screen_v1"
    if args.transfer:
        root = root / "event_transfer"
    if args.arm == "event-blind":
        print(f"{blind_events(root)} distinct event reports ready for independent rating")
        return 0
    if args.arm == "calibration-blind":
        print(f"{calibration_blind(args.private, root)} fixed-route calibration reports ready for independent rating")
        return 0
    if args.arm == "joint-span-replay":
        print(f"{len(replay_joint(root))} joint projections replayed without model calls")
        return 0
    arm = {"profiles": profile_baseline, "events": event_baseline, "event-review": event_review,
           "event-joint": event_joint}[args.arm]
    results = arm(args.private, root, args.workers)
    for row in results:
        if row.get("state") == "RESOURCE_BLOCKED":
            print(f"{row['id']} {row['state']} {row['message']}")
        else:
            costs = [row["cost"]] if "cost" in row else [arm["cost"] for arm in row["arms"].values()]
            print(f"{row['id']} saved {sum(cost['actual_calls'] for cost in costs)} new call(s)")
    return any(row.get("state") == "RESOURCE_BLOCKED" for row in results)


if __name__ == "__main__":
    raise SystemExit(main())
