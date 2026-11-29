"""A bounded, offline click environment for the fictional V10 pilot."""

from collections import Counter, deque


class Navigation:
    def __init__(self, world):
        if type(world["budget"]) is not int or world["budget"] < 0:
            raise ValueError("Budget must be a non-negative page count")
        self.target = world["target"]
        self.public = {}
        for page in world["pages"]:
            if page["id"] in self.public:
                raise ValueError("Duplicate page ID")
            self.public[page["id"]] = {key: page[key] for key in ("id", "kind", "author", "lines", "links")}
        self.roots = tuple(world["roots"])
        if not self.roots or len(set(self.roots)) != len(self.roots) or not set(self.roots) <= self.public.keys():
            raise ValueError("Invalid roots")
        if any(self.public[key]["kind"] != "target" for key in self.roots):
            raise ValueError("Initial pages must be target posts")
        for page in self.public.values():
            for link in page["links"]:
                destination = self.public[link["to"]]
                if (set(link) != {"to", "kind", "label", "author"}
                        or (link["kind"], link["author"]) != (destination["kind"], destination["author"])):
                    raise ValueError("Broken public link data")
        self.budget = world["budget"]

    def options(self, path):
        available = {}
        seen = set(path)
        for origin in path:
            for link in self.public[origin]["links"]:
                to = link["to"]
                if to not in seen:
                    row = available.setdefault(to, link | {"seen_on": []})
                    row["seen_on"].append(origin)
        return list(available.values())

    def observation(self, path):
        self.replay(path)
        remaining = self.budget - (len(path) - len(self.roots))
        return {"target": self.target, "remaining_visits": remaining,
                "pages": [self.public[k] for k in path], "choices": self.options(path) if remaining else []}

    def replay(self, path):
        initial = len(self.roots)
        if tuple(path[:initial]) != self.roots or len(path) - initial > self.budget:
            raise ValueError("Path exceeds the disclosed roots or budget")
        for i in range(initial, len(path)):
            if path[i] not in {edge["to"] for edge in self.options(path[:i])}:
                raise ValueError("An unopened, repeated or unlisted choice was requested")

    def search(self, allowed=None):
        """Enumerate reachable page sets and keep a legal path witness for each."""
        pending = deque([self.roots])
        seen = {frozenset(self.roots)}
        while pending:
            path = pending.popleft()
            yield path
            if len(path) - len(self.roots) >= self.budget:
                continue
            for link in self.options(path):
                if allowed is not None and link["author"] not in allowed:
                    continue
                extension = (*path, link["to"])
                key = frozenset(extension)
                if key not in seen:
                    seen.add(key)
                    pending.append(extension)

    def lines(self, path):
        return {item["id"] for key in path for item in self.public[key]["lines"]}


def interaction_rank(observation):
    """Rank by visible same-account cross-post interaction frequency."""
    distinct, total = Counter(), Counter()
    open_authors = {p["author"] for p in observation["pages"] if p["kind"] != "target"}
    for page in observation["pages"]:
        if page["kind"] != "target":
            continue
        speakers = [line["speaker"] for line in page["lines"] if line.get("speaker")]
        distinct.update(set(speakers))
        total.update(speakers)
    return sorted(observation["choices"], key=lambda edge: (-distinct[edge["author"]], -total[edge["author"]],
                  -int(edge["author"] in open_authors), edge["to"]))


def available_facts(events, lines):
    return {(event["id"], name) for event in events for name, field in event["fields"].items()
            if any(set(witness) <= lines for witness in field["supports"])}


def opportunity(environment, events, path):
    environment.replay(path)
    initial = available_facts(events, environment.lines(environment.roots))
    possible = available_facts(events, environment.lines(environment.public)) - initial
    selected_authors = {environment.public[k]["author"] for k in path[len(environment.roots):]}
    any_path = list(environment.search())

    def summarize(paths):
        witnesses = [(p, available_facts(events, environment.lines(p)) - initial) for p in paths]
        best_path, biggest = max(witnesses, key=lambda w: (len(w[1]), -len(w[0])))
        ever = set().union(*(facts for _, facts in witnesses))
        return {"max_count": len(biggest), "path": best_path, "facts": sorted(biggest), "ever": sorted(ever)}

    unrestricted = summarize(any_path)
    restricted = summarize(environment.search(selected_authors))
    acquired = available_facts(events, environment.lines(path)) - initial
    ledger = {"initial_facts": sorted(initial), "full_graph_new_facts": sorted(possible),
              "unrestricted": unrestricted, "selected_authors_only": restricted, "acquired": sorted(acquired),
              "legal_page_sets": len(any_path), "paid_visits": len(path) - len(environment.roots),
              "account_selection_gap": unrestricted["max_count"] - restricted["max_count"],
              "within_account_gap": restricted["max_count"] - len(acquired)}
    all_reachable = {tuple(fact) for fact in unrestricted["ever"]}
    ledger["budget_unreachable"] = sorted(possible - all_reachable)
    return ledger
