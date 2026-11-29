"""Choose a feasible combination of hypothesized witness routes using the visible menu."""

from itertools import combinations

from src.v10_navigation import interaction_rank


def choose_completion(observation, answer, ignore_cost=False):
    menu = {entry["to"]: i for i, entry in enumerate(observation["choices"])}
    visible = {line["id"] for page in observation["pages"] for line in page["lines"]}
    remaining = observation["remaining_visits"]
    if not menu:
        raise ValueError("No legal navigation action is available")
    plans = parse_plans(answer, menu, visible)
    best = None
    for size in range(1, len(plans) + 1):
        for items in combinations(plans, size):
            if len({(i["anchor"], i["field"]) for i in items}) != size:
                continue
            breakdown = {}
            for item in items:
                for entry, depth in item["entries"].items():
                    future = 0 if ignore_cost else depth - 1
                    breakdown[entry] = breakdown.get(entry, 1) + future
            total = sum(breakdown.values())
            if total > remaining:
                continue
            value = sum(item["confidence"] for item in items)
            first = min(breakdown, key=lambda i: (breakdown[i], menu[i]))
            priority = (value, -total, -menu[first])
            if best is None or priority > best[0]:
                best = (priority, first, items, breakdown)
    if best is None:
        reason = ("predicted_routes_exceed_remaining_budget" if plans else "empty_plan_list"
                  if isinstance(answer, dict) and answer.get("plans") == [] else "no_valid_forecast")
        return interaction_rank(observation)[0]["to"], {"source": "fallback", "reason": reason, "parsed_plans": plans}
    return best[1], {"source": "forecast", "selected_plans": list(best[2]), "estimated_route_cost": best[3], "parsed_plans": plans}


def parse_plans(answer, menu, visible):
    if not isinstance(answer, dict) or not isinstance(answer.get("plans"), list):
        return []
    plans = []
    for proposal in answer["plans"][:8]:
        if not isinstance(proposal, dict):
            continue
        claim, anchor, field = (proposal.get(k) for k in ("claim", "anchor", "field"))
        confidence, citations, entries = (proposal.get(k) for k in ("confidence", "cites", "entries"))
        if (not isinstance(claim, str) or not claim.strip() or len(claim) > 120
                or not isinstance(anchor, str) or anchor not in visible or field not in ("participation", "role", "time", "state", "label")
                or type(confidence) is not int or confidence not in (1, 2)
                or not isinstance(citations, list) or anchor not in citations
                or any(not isinstance(c, str) or c not in visible for c in citations)
                or not isinstance(entries, list) or not 1 <= len(entries) <= 3):
            continue
        costs = {}
        for entry in entries:
            if not isinstance(entry, dict):
                break
            key, cost = entry.get("next"), entry.get("total_pages")
            if (not isinstance(key, str) or key not in menu or key in costs
                    or type(cost) is not int or not 1 <= cost <= 6):
                break
            costs[key] = cost
        else:
            plans.append({"claim": " ".join(claim.casefold().split()), "anchor": anchor, "field": field, "confidence": confidence,
                          "cites": sorted(set(citations)), "entries": costs})
    return plans
