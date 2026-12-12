"""Offline, post-completion scoring only. No calls to models or network services."""
from itertools import combinations

from ..sol500_eval_20261211 import evaluate as scoring
from ..sol500_eval_20261211 import recount30 as recount
from .experiment import once, scan
from .protocol import encode, public_schema, questions, read, sha


def decision_map(doc):
    """Accept a keyed map or the rubric's decisions list. An explicit U is final."""
    if isinstance(doc, dict) and "decisions" in doc:
        doc = doc["decisions"]
    if isinstance(doc, list):
        labels = {}
        for item in doc:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise ValueError("each semantic decision needs an anonymous ID")
            if item["id"] in labels:
                raise ValueError("duplicate semantic decision ID")
            labels[item["id"]] = item
    elif isinstance(doc, dict):
        labels = doc
    else:
        raise ValueError("expected an ID mapping or decisions list")
    for key, item in labels.items():
        label = item.get("label") if isinstance(item, dict) else item
        if label not in ("C", "W", "A", "U"):
            raise ValueError("semantic decisions need an explicit C, W, A or U")
        if isinstance(item, dict) and item.get("id", key) != key:
            raise ValueError("semantic decision ID differs from its key")
    return labels


def panel(predictions, ids):
    result = {"arms": {}, "paired": {}}
    for name, rows in predictions.items():
        result["arms"][name] = recount.outcomes({q: rows[q] for q in sorted(ids & rows.keys())})
    for left, right in combinations(predictions, 2):
        same = sorted(ids & predictions[left].keys() & predictions[right].keys())
        if same:
            sides = [{q: predictions[a][q] for q in same} for a in (left, right)]
            result["paired"][left + "__" + right] = recount.compare(*sides)
    return result


def score(run, config, reference, decisions=None):
    summary, predictions, _, _ = scan(run, config)
    if summary["pending"]:
        raise ValueError("finish all planned stages before opening a reference")
    doc = read(reference)
    qs = [q for t in config["targets"] for q in questions(t)[1]]
    refs = scoring.reference_rows(doc["truth"], qs)
    selected = set(refs)
    evidence = doc.get("full_status")
    if evidence is not None and (not isinstance(evidence, dict) or
            any(evidence.get(q) not in recount.STATES for q in selected)):
        raise ValueError("full_status must cover each selected question with a known audit label")
    labels = decision_map(read(decisions)) if decisions else {}
    schema = public_schema()
    scored, blind = {}, {}
    for arm, rows in predictions.items():
        results = {}
        for qid, answer in rows.items():
            field = qid.split("__", 1)[1]
            ref = refs[qid]
            outcome = scoring.classify(field, answer, ref, {})
            if "semantic_id" in outcome:
                key = outcome["semantic_id"]
                blind[key] = {"id": key, "field": field, "definition": schema[field]["definition"],
                              "candidate": answer["value"], "reference": scoring.semantic_reference(field, ref),
                              "precommitted_aliases_or_members": ref["accepted"],
                              "field_rule": schema[field].get("scoring", "按普通语义判断，等价不要求逐字相同。"),
                              "max_inclusive_years": scoring.YEAR_LIMITS.get(field),
                              "multi_value": field in scoring.MULTI}
                if key in labels:
                    outcome = scoring.classify(field, answer, ref, labels)
            results[qid] = {**answer, **outcome}
        scored[arm] = results
    if labels.keys() - blind.keys():
        raise ValueError("unknown semantic decision IDs")
    report = {"source": config["source"], "model": config["model"], "method": config["method"],
              "official_replay": False, "reference_sha256": sha(reference.read_bytes()),
              "decisions_sha256": sha(decisions.read_bytes()) if decisions else None,
              "semantic_items_pending": len(blind.keys() - labels.keys()),
              "all_30": panel(scored, selected), "full_supported_plus_partial": None}
    if evidence is not None:
        main = {q for q in selected if evidence[q] in ("supported", "partial")}
        report["full_supported_plus_partial"] = panel(scored, main)
        report["full_supported_only"] = panel(scored, {q for q in main if evidence[q] == "supported"})
    out = run / "scores" / sha(encode(report))[:16]
    pending = [blind[k] for k in sorted(blind.keys() - labels.keys())]
    once(out / "review_items.json", encode(pending))
    for i in range(0, len(pending), 40):
        once(out / "review_prompts" / f"batch{i // 40 + 1:04d}.md",
             scoring.semantic_prompt(pending[i:i + 40]).encode("utf-8"))
    once(out / "scores.json", encode(scored))
    once(out / "report.json", encode(report))
    return {"source": config["source"], "report": str(out / "report.json"),
            "semantic_items_pending": report["semantic_items_pending"],
            "has_full_audit": evidence is not None, "official_replay": False}
