"""Trusted backend. Only returned observations and visible action labels go to a policy."""
from collections import deque
from copy import deepcopy
from pathlib import Path
from .study_io import digest, load, rows, save


class Replay:
    def __init__(self, snapshot, budget=24):
        if budget < 1:
            raise ValueError("initial profile costs one visit")
        self.path = Path(snapshot)
        self.entry = load(self.path / "entry.json")
        page_rows = rows(self.path / "pages.jsonl")
        self.pages = {p["id"]: p for p in page_rows}
        if len(self.pages) != len(page_rows):
            raise ValueError("duplicate page")
        self.version = digest([self.entry, page_rows])
        self.budget = budget
        self.seen = {}
        self.frontier = {self.entry["start"]: {"to": self.entry["start"], "kind": "open_profile", "label": "目标主页"}}
        self.log = []
        self.step(self.entry["start"])

    def step(self, key):
        if key in self.seen:
            self.log.append({"action": key, "status": "cached", "cost": 0})
            return deepcopy(self.seen[key])
        if key not in self.frontier or len(self.seen) >= self.budget:
            reason = "not_visible" if key not in self.frontier else "budget"
            self.log.append({"action": key, "status": reason, "cost": 0})
            raise ValueError(reason)
        page = self.pages[key]
        observed = deepcopy(page)
        self.seen[key] = observed
        self.frontier.pop(key)
        for edge in observed["actions"]:
            if edge["to"] not in self.pages:
                raise ValueError("broken entry")
            if edge["to"] not in self.seen:
                self.frontier.setdefault(edge["to"], edge)
        self.log.append({"action": key, "status": "read", "cost": 1})
        return deepcopy(observed)

    def actions(self):
        return deepcopy(list(self.frontier.values())) if len(self.seen) < self.budget else []

    def state(self):
        return {"target_id": self.entry["target"], "spent": len(self.seen), "budget": self.budget,
                "pages": deepcopy(list(self.seen.values())), "actions": self.actions()}

    def checkpoint(self, storage):
        record = {"snapshot": self.version, "budget": self.budget, "trace": self.log}
        token = digest(record)
        save(Path(storage) / (token + ".json"), record)
        return token

    @classmethod
    def restore(cls, snapshot, token, storage):
        if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
            raise ValueError("invalid checkpoint")
        record = load(Path(storage) / (token + ".json"))
        if digest(record) != token:
            raise ValueError("checkpoint changed")
        run = cls(snapshot, record["budget"])
        if run.version != record["snapshot"]:
            raise ValueError("snapshot changed")
        for expected in record["trace"][1:]:
            try:
                run.step(expected["action"])
            except ValueError:
                if expected["status"] not in ("not_visible", "budget"):
                    raise
            if run.log[-1] != expected:
                raise ValueError("checkpoint differs on replay")
        return run


def shortest_paths(pages, start):
    """Evaluator only. Shortest path to one page, never exposed by Replay."""
    routes = {start: (start,)}
    todo = deque([start])
    while todo:
        here = todo.popleft()
        for action in pages[here]["actions"]:
            there = action["to"]
            if there not in routes:
                routes[there] = routes[here] + (there,)
                todo.append(there)
    return routes
