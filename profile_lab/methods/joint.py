"""Adapt open, cited semantic factors to the existing joint MILP."""

from collections import Counter, defaultdict
from itertools import combinations
import re
import time

from profile_lab.methods.planning import OBSERVATION_GUIDE
from profile_lab.navigation import OBSERVED, digest
from profile_lab.output import OUTPUT_SPEC, evidence_spans, report
from src.joint_model import Joint
from src.joint_model import ROLES, link, role


JOINT_SPEC = """Work across the already-read pages, independent of which person is queried.
Return an object {people:{person_id:RESULT}, mentions:[...], aliases:[...], sources:[...], queries:[...]}.
Produce RESULT for each requested visible person using the common schema. For an actual attendance or
explicit absence, RESULT.experiences rows also include anchor (the relevant mention id).
Record all relevant open event mentions with {id,activity,evidence:[{source_id,quote}]} including
nearby plausible alternatives, explicitly different sessions, corrected statements, plans and unclear
mentions. Use short alphanumeric mention ids. Alias rows {id,candidates:[visible person ids]} name
genuinely ambiguous references. No identifiers beyond the visible people.
Each sources row {id,evidence:[{source_id,quote}],same_origin:[evidence...],readings:[[TERM,...],...]}
stands for one original claim and its explicit derivatives. Use one group for explicit repeats; keep
independent contradictions separate. Omit an old statement as a vote only when its observed context
expressly retracts it. Choose direct and alternative readings only when licensed by visible text.
A TERM is {kind:"same",mentions:[m1,m2],scores:{"yes":...,"no":...}}, or
{kind:"role",person:person_id,mention:m1,scores:{present:...,absent:...,unknown:...}}, or
{kind:"alias",alias:id,scores:{all candidate ids and unknown:...}}.
Scores are integers -2,-1,0,1,2. Use 0 for materially unresolved; 'invited' is not 'absent' or
'present'. To get full positive contribution, necessary event correspondence, alias and actual
participation terms must be in the same reading. Don't give positive role support to party mentions,
authorship, plans, unknowns or generic approval. A query is {person,mention,value,support:[source ids]}.
Provide a query for actual presence or absence only if source ids jointly support event, person
binding and participation, including witness quotes. Allow competing explanations; do not discard them.
""" + OUTPUT_SPEC
ID = re.compile(r"^[a-zA-Z0-9_-]{1,40}$")


def typed_rows(packet, key):
    entries = packet.get(key, [])
    return [row for row in entries if isinstance(row, dict)] if isinstance(entries, list) else []


def factor(term, mentions, aliases, people):
    if not isinstance(term, dict):
        raise ValueError("Invalid factor term")
    kind = term.get("kind")
    if kind == "same":
        pair = term.get("mentions")
        if not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]:
            raise ValueError("Same-event term requires two mentions")
        variable = link(*(mentions[x]["id"] for x in pair))
        domain = {"yes", "no"}
        anchors = frozenset(pair)
    elif kind == "role":
        mention, person = term["mention"], term["person"]
        if person not in people:
            raise ValueError("Role for an unseen person")
        variable = role(person, mentions[mention]["id"])
        domain = set(ROLES)
        anchors = frozenset([mention])
    elif kind == "alias":
        alias = term["alias"]
        variable = "alias." + alias
        domain = set(aliases[alias]) | {"unknown"}
        anchors = frozenset()
    else:
        raise ValueError("Unknown factor kind")
    scores = term.get("scores")
    if (not isinstance(scores, dict) or set(scores) != domain or
            any(type(val) is not int or not -2 <= val <= 2 for val in scores.values())):
        raise ValueError("Invalid factor scores")
    return {"var": variable, "scores": scores}, anchors


def joint_read(session, reader, method="rj", seconds=2, delta=1):
    people = session.seen_people()
    seen = session.seen_records()
    packet = {"visible_people": people, "opened_pages": session.pages}
    if session.protocol == OBSERVED:
        raw = reader.ask("open_joint_observed_v2", JOINT_SPEC + OBSERVATION_GUIDE, packet)
    else:
        raw = reader.ask("open_joint_v1", JOINT_SPEC, packet)
    mentions = {}
    for record in typed_rows(raw, "mentions"):
        name = record.get("id")
        cites = evidence_spans(record.get("evidence"), seen)
        if isinstance(name, str) and ID.fullmatch(name) and cites:
            ref = cites[0]
            stable = digest([ref["source_id"], ref["start"], ref["end"]])[:23]
            if all(row["id"] != stable for row in mentions.values()):
                mentions[name] = {"id": stable, "cites": cites, "activity": record.get("activity")}
    alias = {row["id"]: sorted({p for p in row["candidates"] if p in people})
             for row in typed_rows(raw, "aliases")
             if isinstance(row.get("id"), str) and ID.fullmatch(row["id"])
             and isinstance(row.get("candidates"), list) and all(isinstance(p, str) for p in row["candidates"])}
    atoms, atom_ids, signatures = [], {}, set()
    invalid_factors = 0
    for row in typed_rows(raw, "sources"):
        raw_id = row.get("id")
        cites = evidence_spans(row.get("evidence"), seen)
        if not isinstance(raw_id, str) or not cites or not isinstance(row.get("readings"), list):
            invalid_factors += 1
            continue
        origins = cites + evidence_spans(row.get("same_origin"), seen)
        first = cites[0]
        signature = {(r["source_id"], r["start"], r["end"]) for r in origins}
        if raw_id in atom_ids or signature & signatures:
            invalid_factors += 1
            continue
        try:
            term_rows, anchors = [], set()
            for reading in row["readings"]:
                parsed = [factor(term, mentions, alias, people) for term in reading]
                if not parsed:
                    raise ValueError("Empty reading")
                term_rows.append([term for term, _ in parsed])
                anchors.update(k for _, terms in parsed for k in terms)
            if not term_rows:
                raise ValueError("Empty source")
        except (KeyError, ValueError, TypeError):
            invalid_factors += 1
            continue
        atom = digest([first["source_id"], first["start"], first["end"]])[:23]
        atoms.append({"source": atom, "readings": term_rows})
        atom_ids[raw_id] = (atom, cites, anchors, term_rows)
        signatures.update(signature)
    # Merge blocks across every factor's scope, including shared aliases. Leave isolated mentions open.
    groups = [{mentions[name]["id"]} for name in mentions]
    for _, _, anchors, readings in atom_ids.values():
        block = {mentions[name]["id"] for name in anchors}
        block |= {term["var"] for reading in readings for term in reading if term["var"].startswith("alias.")}
        if not block:
            continue
        others = [items for items in groups if items & block]
        block.update(item for items in others for item in items)
        groups = [items for items in groups if items not in others] + [block]
    start = time.monotonic()
    solvers, decisions, gaps, assigned = {}, {}, [], {}
    skipped_components = Counter()
    for group in groups:
        member_mentions = sorted(group - {key for key in group if key.startswith("alias.")})
        group_atoms = [atom for atom in atoms if any(
            term["var"] in group or any(m in term["var"].split(".") for m in member_mentions)
            for reading in atom["readings"] for term in reading)]
        group_people = sorted({term["var"].split(".")[1] for atom in group_atoms for reading in atom["readings"]
                               for term in reading if term["var"].startswith("role.")})
        active_aliases = {key: alias[key.split(".", 1)[1]] for key in group if key.startswith("alias.")}
        reason = ("no_mentioned_event" if not member_mentions else "component_limit" if len(member_mentions) > 24
                  else "no_supported_factor" if not group_atoms else "time_budget" if time.monotonic() - start >= seconds
                  else None)
        if reason:
            skipped_components[reason] += 1
            continue
        try:
            solver = Joint(member_mentions, group_people, active_aliases, group_atoms)
            best = solver.solve(seconds=max(0.001, min(0.2, seconds - (time.monotonic() - start))))
        except (KeyError, ValueError):
            skipped_components["solver_rejected"] += 1
            continue
        if not best.get("solution"):
            skipped_components["no_feasible_solution_within_budget"] += 1
        for stable in member_mentions:
            solvers[stable] = (solver, best)
        for var, val in (best["solution"] or {}).items():
            if val == "yes" and var.startswith("same."):
                _, left, right = var.split(".")
                if session.protocol == OBSERVED:
                    a, b = assigned.get(left, left), assigned.get(right, right)
                    root = min(a, b)
                    for member in list(assigned):
                        if assigned[member] in (a, b):
                            assigned[member] = root
                    assigned[left] = assigned[right] = root
                else:
                    assigned[left] = min(left, right, assigned.get(left, left), assigned.get(right, right))
                    assigned[right] = assigned[left]
    raw_queries = sorted(typed_rows(raw, "queries"),
                         key=lambda q: (str(q.get("mention")), str(q.get("person")), str(q.get("value"))))
    for query in raw_queries[:64]:
        person, key, value = (query.get(k) for k in ("person", "mention", "value"))
        if (not isinstance(person, str) or person not in people or not isinstance(key, str)
                or key not in mentions or value not in ("present", "absent")):
            continue
        stable = mentions[key]["id"]
        var = role(person, stable)
        sources = query.get("support", [])
        if not isinstance(sources, list):
            continue
        witnesses = [atom_ids[a] for a in sources if isinstance(a, str) and a in atom_ids]
        positive = any(any(t["var"] == var and t["scores"][value] > 0
                           for t in reading) for witness in witnesses for reading in witness[3])
        info = {"asserted": False, "reason": "no verified local witness"}
        left = seconds - (time.monotonic() - start)
        if positive and stable in solvers and left > 0.002:
            solver, best = solvers[stable]
            if var in solver.domains:
                if method == "j1":
                    info = {"asserted": (best["solution"] or {}).get(var) == value,
                            "support": best, "reason": "best joint explanation"}
                else:
                    info = solver.assess(var, value, [w[0] for w in witnesses], delta,
                                         seconds=min(0.2, left / 2))
        decisions[(person, key, value)] = info
        if not info["asserted"]:
            visible_sources = sorted({cite["source_id"] for w in witnesses for cite in w[1]} |
                                     {cite["source_id"] for cite in mentions[key]["cites"]})
            current_origins = [page["id"] for page in session.pages
                               if {row["id"] for row in page["records"]} & set(visible_sources)]
            if session.protocol == OBSERVED:
                current_origins.extend(origin for source in visible_sources for origin in seen[source].get("seen_on", ()))
            gaps.append({"person": person, "anchor": stable, "activity": mentions[key]["activity"],
                         "disagreements": info.get("disagreements", []), "source_ids": visible_sources,
                         "possible_entries": [a["id"] for a in session.choices()
                                              if set(a["seen_on"]) & set(current_origins)]})
    reports = {}
    for person in people:
        raw_people = raw.get("people", {})
        output = raw_people.get(person, {}) if isinstance(raw_people, dict) else {}
        if not isinstance(output, dict):
            output = {}
        projected, seen_clusters = [], set()
        for entry in typed_rows(output, "experiences"):
            key = entry.get("anchor")
            role_value = {"attended": "present", "absent": "absent"}.get(entry.get("participation"))
            if role_value:
                info = decisions.get((person, key, role_value), {}) if isinstance(key, str) else {}
                if not info.get("asserted"):
                    entry = dict(entry, status="uncertain")
                elif key in mentions:
                    stable = mentions[key]["id"]
                    cluster = assigned.get(stable, stable)
                    if (cluster, role_value) in seen_clusters:
                        continue
                    seen_clusters.add((cluster, role_value))
            projected.append(entry)
        reports[person] = report(dict(output, experiences=projected), seen, person)
    if session.protocol == OBSERVED:
        existing = {(g["person"], g["anchor"]) for g in gaps}
        for person, output in reports.items():
            for item in output["experiences"]:
                if item["status"] != "uncertain" or not item["evidence"]:
                    continue
                key = (person, item["id"])
                if key in existing:
                    continue
                source_ids = {c["source_id"] for c in item["evidence"]}
                origins = {page["id"] for page in session.pages
                           if source_ids & {r["id"] for r in page["records"]}}
                origins.update(origin for source in source_ids for origin in seen[source].get("seen_on", ()))
                gaps.append({"person": person, "anchor": item["id"], "activity": item["title"],
                             "disagreements": [], "source_ids": sorted(source_ids),
                             "possible_entries": [a["id"] for a in session.choices() if origins & set(a["seen_on"])]})
    stats = {
        "mode": method, "mentions": len(mentions), "factors": len(atoms),
        "invalid_factors": invalid_factors, "groups": len(groups),
        "queries": [{"subject": p, "mention": mentions[m]["id"], "value": v, **info}
                    for (p, m, v), info in decisions.items()],
        "seconds": round(time.monotonic() - start, 5)}
    if session.protocol == OBSERVED:
        stats["skipped_components"] = dict(skipped_components)
    return reports, gaps, stats
