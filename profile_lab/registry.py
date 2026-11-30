"""Local method registry. Forks contain immutable copies of prompt or plugin sources."""

import json
from pathlib import Path
import re
from hashlib import sha256

from profile_lab.navigation import OBSERVED, digest
from profile_lab.methods.plugin import IsolatedSelector
from profile_lab.reader import MODEL, EFFORT


DEFAULT_METHOD = "gpt_baseline_v2"

BUILTINS = [
    {"id": DEFAULT_METHOD, "name": "M0 · GPT 导航", "family": "M0", "selector": "gpt",
     "reader": "direct", "status": "recommended", "observation_protocol": OBSERVED,
     "description": "逐页重读，按完整合法菜单导航，并可引用已见预览。"},
    {"id": "gpt_continue_verified_v2", "name": "M0 · GPT 续看和语义核验", "family": "M0",
     "selector": "gpt", "reader": "direct", "status": "development",
     "observation_protocol": OBSERVED, "proposal_policy": "verified", "freeze_prefix": True,
     "description": "冻结共同前缀，给直接 GPT 同等续看、提案和语义复核机会。"},
    {"id": "original_full_v2", "name": "M1 · A / RJ 与缺口反馈", "family": "M1", "selector": "a",
     "reader": "rj", "status": "experimental", "observation_protocol": OBSERVED,
     "description": "按可见互动重建线索，逐页复核字段、兴趣、经历和解释冲突。"},
    {"id": "original_a_j1_v2", "name": "M1 · A / J1", "family": "M1", "selector": "a", "reader": "j1",
     "status": "development", "observation_protocol": OBSERVED,
     "description": "同导航和已见预览，采用最佳联合解释。"},
    {"id": "residual_semantic_v3", "name": "M2 · 残差与语义核验", "family": "M2", "selector": "a", "reader": "rj",
     "status": "experimental", "observation_protocol": OBSERVED, "proposal_policy": "verified",
     "description": "保留冻结原答，核验新增及更正的属性、兴趣与经历提案。"},
    {"id": "gpt_continue_dates_v3", "name": "M0 · GPT 续看与发生时间补全", "family": "M0",
     "selector": "gpt", "reader": "direct", "status": "development", "observation_protocol": OBSERVED,
     "proposal_policy": "verified", "freeze_prefix": True, "refine_event_dates": True,
     "description": "同一核验规则。获证实的同经历时间补全保留父项的标题和原描述。"},
    {"id": "gpt_baseline_explicit_v3", "name": "M0 · GPT 导航与显式证据核验", "family": "M0",
     "selector": "gpt", "reader": "direct", "status": "development", "observation_protocol": OBSERVED,
     "verify_explicit_sex": True, "description": "共同核验性别断言，保留原答与核验理由。"},
    {"id": "original_explicit_v3", "name": "M1 · A / RJ 与显式证据核验", "family": "M1",
     "selector": "a", "reader": "rj", "status": "experimental", "observation_protocol": OBSERVED,
     "verify_explicit_sex": True, "description": "与强 GPT 使用相同的终端显式证据核验。"},
    {"id": "residual_dates_v4", "name": "M2 · 残差和发生时间补全", "family": "M2",
     "selector": "a", "reader": "rj", "status": "experimental", "observation_protocol": OBSERVED,
     "proposal_policy": "verified", "refine_event_dates": True,
     "description": "分开核验经历新增和已知经历的发生时间补全。"},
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
        parents = {"gpt_baseline_v1": None, DEFAULT_METHOD: None,
                   "residual_review_v2": "residual_candidate_v1", "residual_semantic_v3": "residual_review_v2",
                   "gpt_continue_dates_v3": "gpt_continue_verified_v2", "residual_dates_v4": "residual_semantic_v3",
                   "gpt_baseline_explicit_v3": DEFAULT_METHOD, "original_explicit_v3": "original_full_v2"}
        rows = [dict(row, parent_id=parents.get(row["id"],
                     DEFAULT_METHOD if row.get("observation_protocol") == OBSERVED else "gpt_baseline_v1"))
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

    def fork(self, parent_id, name, prompt=None, plugin=None, description="自定义开发版本", *, acceptor=None):
        if not ID.fullmatch(name):
            raise ValueError("Use a lowercase method name with underscores")
        if name in {row["id"] for row in self.all()}:
            raise ValueError("Method exists. Use a new immutable version name.")
        parent = self.get(parent_id)
        row = {key: parent[key] for key in ("family", "selector", "reader", "hold_sex_evidence",
                                             "observation_protocol", "proposal_policy", "freeze_prefix",
                                             "refine_event_dates", "verify_explicit_sex")
               if key in parent}
        if acceptor is not None:
            if "proposal_policy" not in row or acceptor not in ("verified", "defer"):
                raise ValueError("Only a method with proposal review can select a residual acceptor")
            row["proposal_policy"] = acceptor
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
        rows = [{key: row[key] for key in keys} for row in self.all()]
        for row in rows:
            if row["id"] == "gpt_baseline_v1":
                row["status"] = "historical"
                row["name"] = "M0 · 历史入口"
        return rows
