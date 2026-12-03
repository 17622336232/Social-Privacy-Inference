"""Logical label fixtures, never empirical predictions."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from relation_evaluation_labels import labels_at


class LabelContractTests(unittest.TestCase):
    def world(self, role, start="2020-01-01T00:00:00Z", end="2021-01-01T00:00:00Z"):
        return {"world_id": "fixture", "actors": [{"actor_id": "a"}, {"actor_id": "b"}],
                "relations": [{"relation_id": "r", "a": "a", "b": "b", "role": role,
                               "valid_from": start, "valid_to": end}]}

    def test_former_coworker_is_still_personal_acquaintance(self):
        row = labels_at(self.world("coworker_of"), ["b"], "2026-01-01T00:00:00Z")["rows"][0]
        self.assertEqual(row["personal_tie_label"], 1)
        self.assertEqual(row["role_episodes"][0]["state_at_snapshot"], "former")

    def test_online_only_and_future_ties_do_not_establish_personal_tie(self):
        for world in [self.world("online_contact_of"), self.world("friend_of", "2027-01-01T00:00:00Z", None)]:
            row = labels_at(world, ["b"], "2026-01-01T00:00:00Z")["rows"][0]
            self.assertEqual(row["personal_tie_label"], 0)

    def test_parent_direction_and_exclusive_end(self):
        rows = labels_at(self.world("parent_of"), ["a", "b"], "2021-01-01T00:00:00Z")["rows"]
        by_target = {r["target_id"]: r for r in rows}
        self.assertEqual(by_target["a"]["role_episodes"][0]["role"], "child_of")
        self.assertEqual(by_target["b"]["role_episodes"][0]["role"], "parent_of")
        self.assertEqual(by_target["b"]["role_episodes"][0]["state_at_snapshot"], "former")


if __name__ == "__main__":
    unittest.main()
