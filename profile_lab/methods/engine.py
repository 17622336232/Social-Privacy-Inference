"""The shared backend execution path for the Android, web and command-line clients."""

from collections import defaultdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json

from profile_lab.methods.joint import joint_read
from profile_lab.methods.plugin import IsolatedSelector
from profile_lab.methods.planning import OBSERVATION_GUIDE, PLANNING_GUIDE, build_plan, planner_audit
from profile_lab.navigation import LEGACY, OBSERVED, Session, digest
from profile_lab.output import OUTPUT_SPEC, report
from profile_lab.reader import ReaderBlocked
from src.study_io import save


PLAN = """Choose exactly one legal action from choices. Think about what has been learned and which next
step is useful given the remaining budget. You can browse relevant comment authors, compare posts and
replies, verify ambiguous dates/roles or seek missing attributes. The whole goal is precise, supported
attributes and a correctly attributed event timeline for target. Return {"action":"one listed id"}."""
PICK_A = """Use the explicit evidence gaps and interactions to decide which currently legal page can
clarify a person, date, episode or attribute. A weak relation can have useful evidence. Prioritize the
target's supported report, avoid confident guesses, and reconsider after new observations."""
DIRECT = "Read all already-opened materials and construct the report about the target. " + OUTPUT_SPEC


def interactions(session):
    people = defaultdict(list)
    for row in session.seen_records().values():
        if "post_id" in row:
            people[row["author_id"]].append({k: row[k] for k in
                                            ("id", "post_id", "parent_id", "reply_to", "created_at")})
    return {key: sorted(rows, key=lambda item: item["created_at"]) for key, rows in people.items()}


def direct(session, reader, addition="", parent=None, role="direct_read_v1"):
    packet = {"target": session.target, "opened_pages": session.pages}
    if parent:
        packet["frozen_report"] = parent
    instructions = DIRECT + "\n" + addition
    if session.protocol == OBSERVED:
        instructions += OBSERVATION_GUIDE
    return report(reader.ask(role, instructions, packet), session.seen_records(), session.target)


def choose(session, method, reader, custom_prompt, gaps, baseline):
    selector = method["selector"]
    packet = session.snapshot()
    packet["target"] = session.target
    instructions = PLAN
    if selector in ("a", "b", "q"):
        packet.update(interactions=interactions(session), evidence_gaps=gaps)
        instructions += "\n" + PICK_A
    if baseline:
        packet["frozen_report"] = baseline
    response = reader.ask("choose_legal_v1", instructions + "\n" + custom_prompt, packet)
    action = response.get("action")
    legal = {item["id"] for item in session.choices()}
    if isinstance(action, str) and action in legal:
        return action
    packet["invalid_action"] = action
    response = reader.ask("repair_legal_choice_v1", PLAN + "\nChoose the exact listed identifier.", packet)
    action = response.get("action")
    if not isinstance(action, str) or action not in legal:
        raise ReaderBlocked("The reader did not select a legal page after one format repair")
    return action


def choose_observed(session, method, reader, custom_prompt, gaps, latest, *, group_interactions=True):
    packet = dict(session.snapshot(), target=session.target, current_report=latest)
    instructions = PLAN + OBSERVATION_GUIDE
    structured = method["selector"] == "a"
    if structured:
        packet.update(build_plan(session, latest, gaps))
        if not group_interactions:
            rows = [{"interlocutor_id": contact["author_id"], **row}
                    for contact in packet["interlocutors"] for row in contact["timeline"]]
            packet["interlocutors"] = sorted(rows, key=lambda row: (row["published"], row["source_id"]))
        instructions += PLANNING_GUIDE
    response = reader.ask("select_observed_v2", instructions + "\n" + custom_prompt, packet)
    legal = {item["id"] for item in session.choices()}
    action = response.get("action")
    if not isinstance(action, str) or action not in legal:
        packet["invalid_action"] = action
        response = reader.ask("repair_observed_v2", instructions + "\nReturn one exact listed ID.", packet)
        action = response.get("action")
        if not isinstance(action, str) or action not in legal:
            raise ReaderBlocked("The reader did not select a visible page after one repair")
    return action, planner_audit(response, packet, session.seen_records()) if structured else None


def frozen_snapshot(root, session, reader, headline):
    # Exclude compute counters that vary with cache warmth. Hash the immutable answer and eligible trajectory.
    value = {"schema": 1, "dataset": session.graph.hash, "target": session.target,
             "base_pages": [row["id"] for row in session.pages],
             "opened_records": sorted(session.seen_records()), "report": headline,
             "reader_receipts": [{k: row[k] for k in ("request_sha", "response_sha")}
                                 for row in reader.usage]}
    if session.protocol == OBSERVED:
        value.update(observation_protocol=session.protocol, observed_pages=session.pages,
                     terminal_read_request=reader.usage[-1]["request_sha"])
    key = digest(value)
    destination = Path(root) / (key + ".json")
    if destination.exists():
        if json.loads(destination.read_text()) != value:
            raise ReaderBlocked("Frozen baseline snapshot failed verification")
    else:
        save(destination, value)
    return key


def residual(base, candidate, before, baseline_id, *, hold_sex_evidence=False):
    final = {kind: [dict(row) for row in rows] for kind, rows in base.items()}
    proposals = []
    for kind, rows in candidate.items():
        for row in rows:
            if row["status"] not in ("supported", "corrected"):
                continue
            old = next((v for v in base[kind] if v["id"] == row["id"]), None)
            if kind == "experiences" and old is None:
                old = next((v for v in base[kind]
                            if {c["source_id"] for c in v["evidence"]} &
                            {c["source_id"] for c in row["evidence"]}
                            or (v["occurrence_start"] and v["occurrence_start"] == row["occurrence_start"]
                                and v["title"] == row["title"])), None)
            if kind != "experiences" and old and old.get("value") == row.get("value"):
                continue
            if kind == "experiences" and old and all(old.get(k) == row.get(k) for k in
                                                     ("occurrence_start", "occurrence_end", "place",
                                                      "participation", "role", "state", "title")):
                continue
            fresh = [cite for cite in row["evidence"] if cite["source_id"] not in before]
            replacing = old and old["status"] in ("supported", "corrected")
            proposal = {"kind": kind, "candidate": row, "baseline_snapshot_id": baseline_id,
                        "parent_id": old["id"] if old else None,
                        "operation": "correct" if replacing else "add",
                        "new_evidence_count": len(fresh), "decision": "defer",
                        "reason": "该提案需要独立核验。"}
            identity_review = hold_sex_evidence and kind == "attributes" and row["field"] == "sex"
            if identity_review:
                proposal["reason"] = "性别属性需要独立核验，代词及称呼不足以确认。"
            if fresh and not replacing and kind != "experiences" and not identity_review:
                proposal.update(decision="accepted", reason="补充有新原文出处的空白属性或兴趣。")
                if old:
                    final[kind] = [row if v["id"] == old["id"] else v for v in final[kind]]
                elif kind != "interests" or len(final[kind]) < 3:
                    final[kind].append(row)
                else:
                    proposal.update(decision="defer", reason="已有三项主兴趣，保留基线。")
            proposals.append(proposal)
    return final, proposals


def run(graph, target, method, budget, reader, registry, snapshot_root, update=None):
    update = update or (lambda phase, done, expected: None)
    protocol = method.get("observation_protocol", LEGACY)
    session = Session(graph, target, budget, protocol=protocol)
    trace, proposals, baseline, snapshot_id, before = [], [], None, None, set()
    proposal_policy = method.get("proposal_policy")
    verify = proposal_policy in ("verified", "defer")
    continuation = (method["id"] == "gpt_continue_v1" or method["family"] == "M2"
                    or method.get("freeze_prefix", False))
    prefix = min(16, max(1, budget * 2 // 3))
    component = registry.component(method, "plugin.py")
    plugin = IsolatedSelector(component) if component else None
    prompt_source = registry.component(method, "prompt.txt")
    custom = prompt_source.read_text() if prompt_source else ""
    wait_for_parent = bool(plugin and continuation and verify)
    state = plugin.call("initialize", target, {"budget": budget}, None) if plugin and not wait_for_parent else None
    if plugin and not wait_for_parent:
        state = plugin.call("update", state, session.pages[0])
    snapshot = None

    def freeze_parent():
        answer = direct(session, reader)
        record_set = session.seen_records()
        key = frozen_snapshot(snapshot_root, session, reader, answer)
        value = json.loads((Path(snapshot_root) / (key + ".json")).read_text()) if verify else None
        return answer, record_set, key, value
    values = None
    if method["selector"] in ("b", "q"):
        from profile_lab.methods.value import ValueNetwork
        path = registry.weights(method)
        if path is None:
            raise ReaderBlocked("指定方法所需的权重不可用。")
        weights = path.read_bytes()
        if sha256(weights).hexdigest() != method["weights_sha256"]:
            raise ReaderBlocked("指定方法的权重已变更。请另建任务。")
        values = ValueNetwork.load(BytesIO(weights))
    while session.choices():
        update("reading", len(session.pages), budget)
        if continuation and len(session.pages) == prefix:
            baseline, before, snapshot_id, snapshot = freeze_parent()
            if wait_for_parent:
                state = plugin.call("initialize", target, {"budget": budget}, snapshot)
                for page in session.pages:
                    state = plugin.call("update", state, page)
        baseline_id = "gpt_baseline_v2" if protocol == OBSERVED else "gpt_baseline_v1"
        selecting = registry.get(baseline_id) if continuation and baseline is None else method
        gaps, joint, latest, decision = [], None, None, None
        if selecting["reader"] != "direct":
            reports, gaps, joint = joint_read(session, reader, selecting["reader"])
            latest = reports[target]
        elif protocol == OBSERVED:
            latest = direct(session, reader, role="observed_prefix_direct_v2")
        if plugin and (not wait_for_parent or baseline is not None):
            action = plugin.call("select_next", state, session.snapshot(), session.choices(), session.remaining)
        elif values:
            from profile_lab.methods.value import features
            action = max(session.choices(), key=lambda item: values.score(
                features(session, item, gaps), session.seen_people().index(target)))["id"]
        elif protocol == OBSERVED:
            action, decision = choose_observed(session, selecting, reader, custom, gaps, latest)
        else:
            action = choose(session, selecting, reader, custom, gaps, baseline)
        origins = [row["id"] for row in session.pages]
        session.read(action)
        if plugin and (not wait_for_parent or baseline is not None):
            state = plugin.call("update", state, session.pages[-1])
        trace.append({"step": len(session.pages), "action": action, "opened_before": origins,
                      "gaps": gaps, "joint": joint})
        if protocol == OBSERVED:
            trace[-1].update(planner=decision, prefix_report=latest)
    update("synthesis", len(session.pages), budget)
    if continuation and baseline is None:
        baseline, before, snapshot_id, snapshot = freeze_parent()
        if wait_for_parent:
            state = plugin.call("initialize", target, {"budget": budget}, snapshot)
            for page in session.pages:
                state = plugin.call("update", state, page)
    terminal = None
    if method["reader"] == "direct":
        if baseline and protocol == LEGACY and set(before) == set(session.seen_records()):
            outcome = baseline
        else:
            outcome = direct(session, reader, custom, baseline)
    else:
        reports, _, terminal = joint_read(session, reader, method["reader"])
        outcome = reports[target]
    if plugin:
        prof = plugin.call("predict_profile", state)
        exp = plugin.call("predict_experiences", state)
        if prof is not None or exp is not None:
            overridden = {}
            if isinstance(prof, dict):
                overridden.update(prof)
            if isinstance(exp, list):
                overridden["experiences"] = exp
            normalized = report(overridden, session.seen_records(), target)
            if isinstance(prof, dict):
                outcome.update(attributes=normalized["attributes"], interests=normalized["interests"])
            if isinstance(exp, list):
                outcome["experiences"] = normalized["experiences"]
    native = outcome
    if verify:
        from profile_lab.methods.residual_review import review_residual
        additions = plugin.call("propose_changes", snapshot, native, state) if plugin else None
        outcome, proposals = review_residual(
            baseline, native, before, snapshot_id, target=target, seen=session.seen_records(),
            reader=reader, plugin_proposals=additions, opened_pages=session.pages,
            verify=proposal_policy == "verified", refine_event_dates=method.get("refine_event_dates", False))
    elif method["family"] == "M2":
        outcome, proposals = residual(baseline, native, before, snapshot_id,
                                      hold_sex_evidence=method.get("hold_sex_evidence", False))
    field_review = []
    if method.get("verify_explicit_sex"):
        claim = next(row for row in outcome["attributes"] if row["field"] == "sex")
        if claim["status"] in ("supported", "corrected"):
            from profile_lab.methods.residual_review import verify_explicit_sex
            verified, field_review = verify_explicit_sex(claim, target=target, seen=session.seen_records(),
                                                         pages=session.pages, reader=reader)
            outcome = {**outcome, "attributes": [verified if row["field"] == "sex" else row
                                                 for row in outcome["attributes"]]}
    result = dict(outcome, dataset=graph.version, dataset_sha=graph.hash, model=reader.cost()["model"],
                method_id=method["id"], method_version=registry.version(method),
                budget=budget, trace=trace, opened_pages=[page["id"] for page in session.pages],
                opened_record_ids=sorted(session.seen_records()), terminal_joint=terminal,
                baseline_snapshot_id=snapshot_id, native_report=native if verify or method["family"] == "M2" else None,
                changes=proposals, cost=dict(reader.cost(), pages=len(session.pages)))
    if protocol == OBSERVED:
        result["observation_protocol"] = protocol
    if field_review:
        result["field_review"] = field_review
    return result
