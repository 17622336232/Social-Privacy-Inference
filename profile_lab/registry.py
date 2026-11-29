"""Local method registry. Forks contain immutable copies of prompt or plugin sources."""

import json
from pathlib import Path
import re
from hashlib import sha256

from profile_lab.navigation import digest
from profile_lab.methods.plugin import IsolatedSelector
from profile_lab.reader import MODEL, EFFORT


BUILTINS = [
    {"id": "gpt_baseline_v1", "name": "M0 · GPT 导航", "family": "M0", "selector": "gpt",
     "reader": "direct", "status": "recommended", "description": "按同一预算自主浏览并直接形成有据报告。"},
    {"id": "gpt_continue_v1", "name": "M0 · GPT 等预算续看", "family": "M0", "selector": "gpt",
     "reader": "direct", "status": "development", "description": "在相同冻结答卷和轨迹上继续读取，保留完整直答。"},
    {"id": "original_full_v1", "name": "M1 · A / RJ", "family": "M1", "selector": "a",
     "reader": "rj", "status": "experimental", "description": "逐页按证据缺口规划，并检查参加与不参加的替代解释。"},
    {"id": "original_a_j1_v1", "name": "M1 · A / J1", "family": "M1", "selector": "a",
     "reader": "j1", "status": "development", "description": "复用联合因子与约束，采用一个最高分解释。"},
    {"id": "original_b_rj_v1", "name": "M1 · B / RJ", "family": "M1", "selector": "b",
     "reader": "rj", "status": "requires_weights", "description": "按实际 C/E 人物行预测有限路径效用。"},
    {"id": "original_q_rj_v1", "name": "M1 · Q / RJ", "family": "M1", "selector": "q",
     "reader": "rj", "status": "requires_weights", "description": "同监督自由标量路径价值对照。"},
    {"id": "residual_candidate_v1", "name": "M2 · 局部补证", "family": "M2", "selector": "a",
     "reader": "rj", "status": "experimental", "description": "冻结 GPT 基线后，将局部增量保存为可核查提案。"},
    {"id": "residual_review_v2", "name": "M2 · 局部补证与身份复核", "family": "M2", "selector": "a",
     "reader": "rj", "status": "development", "hold_sex_evidence": True,
     "description": "性别与经历的新断言进入待核实，其他新证据沿用父版本提案规则。"},
]
ID = re.compile(r"^[a-z][a-z0-9_]{2,64}$")


class Registry:
    def __init__(self, root, live):
        self.root = Path(root).resolve()
        self.live = live

    def all(self):
        rows = [dict(row, parent_id={"gpt_baseline_v1": None, "residual_review_v2": "residual_candidate_v1"}
                    .get(row["id"], "gpt_baseline_v1"))
                for row in BUILTINS]
        for path in sorted(self.root.glob("*/method.json")):
            row = json.loads(path.read_text())
            identity = row.get("id")
            if not isinstance(identity, str) or path.parent.name != identity or not ID.fullmatch(identity):
                raise ValueError("Invalid local method manifest")
            for ext, checksum in row.get("files", {}).items():
                if ext not in ("prompt.txt", "plugin.py"):
                    raise ValueError("Invalid registered component name")
                if sha256((path.parent / ext).read_bytes()).hexdigest() != checksum:
                    raise ValueError("Registered method changed in place. Create a new version.")
            rows.append(row)
        for row in rows:
            if row["selector"] in ("b", "q"):
                weights = self.weights(row)
                if weights:
                    row["weights_sha256"] = sha256(weights.read_bytes()).hexdigest()
            row["ready"] = (self.live and
                            (row["selector"] not in ("b", "q") or "weights_sha256" in row) and
                            (not row.get("files", {}).get("plugin.py") or IsolatedSelector.available()))
        return rows

    def get(self, identity):
        for row in self.all():
            if row["id"] == identity:
                return row
        raise ValueError("Unknown method")

    @staticmethod
    def version(row):
        return digest({key: val for key, val in row.items() if key != "ready"})

    def weights(self, row):
        selector = row["selector"]
        if selector not in ("b", "q"):
            return None
        path = self.root / "value_weights" / (selector + ".npz")
        return path if path.is_file() else None

    def component(self, row, filename):
        return self.root / row["id"] / filename if filename in row.get("files", {}) else None

    def fork(self, parent_id, name, prompt=None, plugin=None, description="自定义开发版本"):
        if not ID.fullmatch(name):
            raise ValueError("Use a lowercase method name with underscores")
        if name in {row["id"] for row in self.all()}:
            raise ValueError("Method exists. Use a new immutable version name.")
        parent = self.get(parent_id)
        row = {key: parent[key] for key in ("family", "selector", "reader", "hold_sex_evidence")
               if key in parent}
        row.update(id=name, name=name, parent_id=parent_id, status="custom_development",
                   description=description, model=MODEL, effort=EFFORT, interface_version=1,
                   budget_default=24, seed=42, data_contract="public-graph-1",
                   scoring_version="field-ce-1", files={})
        parts = {"prompt.txt": prompt, "plugin.py": plugin}
        collected = {}
        for filename, src in parts.items():
            src = src or self.component(parent, filename)
            if src is None:
                continue
            blob = Path(src).read_bytes()
            if not 0 < len(blob) <= 65536:
                raise ValueError("Component file must be from 1 byte through 64 KiB")
            collected[filename] = blob
            row["files"][filename] = sha256(blob).hexdigest()
        row["version_sha"] = digest(row)
        destination = self.root / name
        destination.mkdir(mode=0o700, parents=True)
        for filename, blob in collected.items():
            (destination / filename).write_bytes(blob)
        (destination / "method.json").write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n")
        return row

    def public(self):
        keys = ("id", "name", "family", "parent_id", "status", "ready", "description")
        return [{key: row[key] for key in keys} for row in self.all()]
