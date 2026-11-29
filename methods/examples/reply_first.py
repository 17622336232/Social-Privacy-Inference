"""A versionable navigation plugin for a development comparison."""

class Plugin:
    def initialize(self, target, config, baseline_snapshot=None):
        return {"target": target, "pages": []}

    def select_next(self, state, observation, legal_actions, budget):
        priority = {"replies": 0, "post": 1, "profile": 2, "comments": 3, "posts": 4}
        return min(legal_actions, key=lambda item: priority.get(item["kind"], 5))["id"]

    def update(self, state, observed_page):
        return {"target": state["target"], "pages": state["pages"] + [observed_page["id"]]}

    def predict_profile(self, state):
        return None

    def predict_experiences(self, state):
        return None

    def propose_changes(self, baseline, candidate, state):
        return None
