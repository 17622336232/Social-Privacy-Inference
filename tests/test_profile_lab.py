import json
from pathlib import Path
import tempfile
import unittest

from profile_lab.app.server import DEFAULT_DATA, Lab
from profile_lab.evaluation import group_bootstrap
from profile_lab.methods.engine import residual
from profile_lab.methods.plugin import IsolatedSelector
from profile_lab.navigation import PublicGraph, Session
from profile_lab.output import evidence_spans
from profile_lab.registry import Registry


class ProfileLabTest(unittest.TestCase):
    def setUp(self):
        self.g = PublicGraph(json.loads(DEFAULT_DATA.read_text()))
        self.target = next(iter(self.g.users))

    def test_legal_page_and_budget(self):
        state = Session(self.g, self.target, 2)
        unnamed = next(key for key in self.g.users if key != self.target)
        with self.assertRaises(ValueError):
            state.read("profile:" + unnamed)
        nxt = state.choices()[0]["id"]
        state.read(nxt)
        self.assertFalse(state.choices())
        with self.assertRaises(ValueError):
            state.read(nxt)
        self.assertEqual(len(state.pages), 2)

    def test_prefix_evidence_and_missing_page(self):
        state = Session(self.g, self.target, 2)
        chosen = next(a["id"] for a in state.choices() if a["kind"] == "post")
        ident = chosen.split(":")[1]
        quote = self.g.posts[ident]["text"][:15]
        cite = [{"source_id": chosen, "quote": quote}]
        self.assertEqual(evidence_spans(cite, state.seen_records()), [])
        state.read(chosen)
        checked = evidence_spans(cite, state.seen_records())[0]
        self.assertEqual((checked["post_id"], checked["start"], checked["end"]), (ident, 0, 15))

    def test_legacy_snapshot_is_unchanged(self):
        baseline = {"attributes": [{"id":"x","value":"济南","status":"supported","field":"location",
                                   "evidence":[{"source_id":"old"}]}], "interests": [], "experiences": []}
        proposal = {"attributes": [{"id":"x","value":"青岛","status":"supported","field":"location",
                                   "evidence":[{"source_id":"new"}]}], "interests": [], "experiences": []}
        after, journal = residual(baseline, proposal, {"old"}, "snapshot")
        self.assertEqual(baseline, after)
        self.assertEqual(journal[0]["operation"], "correct")
        self.assertEqual(journal[0]["decision"], "defer")

    def test_method_versions_preserve_components(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "patch.txt"
            p.write_text("a new dataset-only prompt")
            methods = Registry(Path(folder) / "registered", False)
            methods.fork("gpt_baseline_v1", "demo_fork", prompt=p)
            p.write_text("another revision")
            self.assertEqual(methods.component(methods.get("demo_fork"), "prompt.txt").read_text(),
                             "a new dataset-only prompt")

    def test_private_plugin_cannot_open_workspace_file(self):
        if not IsolatedSelector.available():
            self.skipTest("bwrap not installed")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            marker = root / "reference.json"
            marker.write_text("outside")
            plugin = root / "sandbox_probe.py"
            plugin.write_text("from pathlib import Path\nfrom socket import if_nameindex\n"
                              "class Plugin:\n def initialize(self, target, config, baseline):\n"
                              "  return [Path(target).is_file(), [name for _, name in if_nameindex()]]\n")
            file_visible, interfaces = IsolatedSelector(plugin).call("initialize", str(marker), {}, None)
            self.assertFalse(file_visible)
            self.assertNotIn("eth0", interfaces)

    def test_pair_statistics(self):
        actual = group_bootstrap({"one": [0, 2], "two": [3]})
        self.assertEqual(actual["mean"], 2)
        self.assertEqual(actual["95_percent"], [1, 3])


if __name__ == "__main__":
    unittest.main()
