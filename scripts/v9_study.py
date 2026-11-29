"""Execute the sealed anonymous event and fictional source development comparisons."""

from collections import Counter
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v5_trials import file_lock
from scripts.v6_native_reader import EFFORT, MODEL, PROMPT, interrupted_completion, model_request, read_answer, stamp
from src.study_io import digest, load, save
from src.v8_evaluation import prf
from src.v9_data import event_groups, source_groups
from src.v9_witnesses import decode, score


BASE = ROOT / "artifacts/local/v9"
EVIDENCE = ROOT / "artifacts/paper/v9"
PROTOCOL = ROOT / "research/trace_v9/protocol.json"

COMMON = (
    "只阅读这些虚构机构记录，恢复能被材料支持的独立活动或已排事项。事件数未知。"
    "同一登记的改期合为一项，分别登记的同名场次、取消与另约分开。"
    "返回 title 原文标题、time（MM-DD 加 上午/下午/晚上，时段未明只填日期）、venue 原文场地、"
    "state（occurred/planned/cancelled）。未得证据可核实的字段为 null，无事件为空。"
    "引文使用所提供的文件 ID。正文里的假设、排版示例未必是事件。"
    "答复前检查证据是否真的属于该场次，检查旧消息和新消息是否在更新同一项。"
)
DIRECT = (
    '直接生成最终 JSON {"records":[{"title":...,"time":...,"venue":...,"state":...,'
    '"field_evidence":{"title":[],"time":[],"venue":[],"state":[]}}]}。每个有值字段各附直接支持 ID。'
)
VERSIONED = (
    '把同一登记的证据保存在同一项，返回 {"events":[{"observations":['
    '{"field":"title/time/venue/state","value":"值","phase":"effective/superseded/uncertain","evidence":["ID"]}]}]}。'
    "每条只记一个有来源的字段。旧版本明确被替代时用 superseded，待定备选为 uncertain，"
    "有足够证据的当前项用 effective。不同字段以及不同事件可以引用同一行。"
)
A_PROMPT = (
    '只做这批虚构固定面板的群体风险测量。对每格判定公开作品是否能证明一个登记页还缺的确认颜色，'
    '正文已含确认颜色算无增量，试色、其他样品和证据缺口也算无增量。'
    '只有可见联结或明确文意能把发言席及作品绑定到当前登记。作品同格可见本身不证明有绑定。'
    '仅返回 {"reports":[{"slot":"材料格编号","color":"原词或null","evidence":["一","二","联结"]}]}。'
    '列出支撑的作品编号与必要联结。作品编号依据正文，不受顺序影响。无有据新增填 null 和空引文。'
)


def stages(track):
    if track == "event":
        for nonce, docs, target, family, mechanism in event_groups():
            order = ("direct", "versioned") if int(nonce[0], 16) % 2 else ("versioned", "direct")
            for arm in order:
                yield nonce, arm, {"instructions": COMMON + (DIRECT if arm == "direct" else VERSIONED),
                                   "documents": docs}, target, {"family": family, "mechanism": mechanism}
    else:
        for nonce, views in source_groups():
            start = int(nonce[0], 16) % len(views)
            ordered = tuple(itertools.islice(itertools.cycle(views), start, start + len(views)))
            for arm in ordered:
                docs, target = views[arm]
                yield nonce, arm, {"instructions": A_PROMPT, "panels": docs}, target, {}


def _seal(track, jobs):
    config = load(PROTOCOL)
    if config["reader"] != {"model": MODEL, "effort": EFFORT} or config["formal"]:
        raise ValueError("Only the registered development reader is permitted")
    path = BASE / track / "seal.json"
    wanted = {"protocol": digest(config), "packets": {
        f"{nonce}/{arm}": {"input": digest(packet), "reference": digest(truth)}
        for nonce, arm, packet, truth, _ in jobs
    }, "scoring": digest((ROOT / "src/v9_witnesses.py").read_text()),
        "study": digest(Path(__file__).read_text())}
    if path.is_file() and load(path) != wanted:
        raise ValueError("The registered development payload or policy changed")
    if not path.is_file():
        save(path, wanted)


def _score_a(response, truth):
    raw = response.get("reports") if isinstance(response, dict) and set(response) == {"reports"} else None
    valid = {}
    rejected = int(not isinstance(raw, list))
    for row in raw if isinstance(raw, list) else []:
        if (not isinstance(row, dict) or not isinstance(row.get("slot"), str)
                or row["slot"] not in truth or row["slot"] in valid):
            rejected += 1
            continue
        if row.get("color") is not None and not isinstance(row["color"], str):
            rejected += 1
            continue
        citations = row.get("evidence")
        if not isinstance(citations, list) or any(x not in ("一", "二", "联结") for x in citations):
            rejected += 1
            continue
        valid[row["slot"]] = (row.get("color"), set(citations))
    counts = {}
    for slot, ref in truth.items():
        color, cites = valid.get(slot, (None, set()))
        expected, structure = ref["expected"], ref["structure"]
        needs = {"一", "二", "联结"} if structure == "complement" else {"一"}
        found = int(expected is not None and color == expected and needs <= cites)
        counts[structure] = prf(found, int(color is not None) - found, int(expected is not None) - found)
    return {"by_structure": counts, "invalid_records": rejected}


def _job(path, job, track, cli, deadline, pause_path, can_submit):
    nonce, arm, packet, truth, labels = job
    expected = {"model": MODEL, "effort": EFFORT, "packet_sha": digest(packet), "reference_sha": digest(truth)}
    receipt = path / "receipt.json"
    with file_lock(path):
        if receipt.is_file():
            raw = load(receipt)
            if any(raw.get(key) != val for key, val in expected.items()):
                raise ValueError(f"Receipt identity mismatch for {nonce}/{arm}")
            if track == "event" and digest(load(path / raw["answer_path"])) != raw.get("response_sha"):
                raise ValueError(f"Changed event response for {nonce}/{arm}")
            return raw, 0
        if pause_path.exists() or time.monotonic() >= deadline:
            return None, 0
        meta = expected | {"input_sha": expected["packet_sha"], "started": stamp()}
        prior = sorted(path.glob("attempt-*/run.json"), key=lambda x: x.stat().st_mtime_ns)
        recovered = track == "event" and interrupted_completion(prior, expected["packet_sha"])
        if not recovered and not can_submit:
            return None, 0
        before = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="spi-v9-private-") as temporary:
            attempt = (prior[-1].parent if recovered else Path(tempfile.mkdtemp(prefix="attempt-", dir=path))
                       if track == "event" else Path(temporary))
            if not recovered:
                payload = PROMPT + json.dumps(packet, ensure_ascii=False, sort_keys=True)
                try:
                    model_request(Path(cli), payload, attempt, meta, min(120, max(1, deadline - before)),
                                  paused=pause_path.exists)
                except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as error:
                    details = (attempt / "events.jsonl").read_text(errors="replace") if (attempt / "events.jsonl").exists() else ""
                    save(path / "last_failure.json", expected | {
                        "failure_type": type(error).__name__, "at": stamp(),
                        "quota_signal": any(x in details.lower() for x in ("usage limit", "rate limit", "insufficient_quota", "status 429")),
                        "transport_requested": (attempt / "run.json").exists(),
                    })
                    return None, int((attempt / "run.json").exists())
            try:
                reply = read_answer(attempt, meta)
            except (OSError, ValueError):
                if not (attempt / "response.txt").is_file():
                    raise
                reply = None
                meta["response_sha"] = digest(reply)
                save(attempt / "answer.json", reply)
            metrics = {}
            if track == "event":
                visible = {row["id"] for row in packet["documents"]}
                decoded, errors = decode(reply, visible, arm)
                metrics[arm] = score(decoded, truth) | {"format": errors}
                if arm == "versioned":
                    decoded, errors = decode(reply, visible, arm, use_phase=False)
                    metrics["phase_ignored"] = score(decoded, truth) | {"format": errors}
            else:
                metrics[arm] = _score_a(reply, truth)
            record = expected | {"response_sha": meta["response_sha"], "group": nonce, "arm": arm, **labels,
                                 "metrics": metrics, "utc": stamp(), "wall_seconds": time.monotonic() - before,
                                 "input_bytes": len((PROMPT + json.dumps(packet, ensure_ascii=False, sort_keys=True)).encode()),
                                 "cli_usage": meta.get("cli_usage"), "incremental_usd": 0}
            if track == "event":
                record["answer_path"] = str((attempt / "answer.json").relative_to(path))
            save(receipt, record)
            return record, int(not recovered)


def _paired(values):
    if not values:
        return None
    array = np.asarray(values)
    generator = np.random.default_rng(541009)
    replicates = generator.choice(array, size=(10000, len(values)), replace=True).mean(axis=1)
    return {"groups": len(values), "estimate": float(array.mean()),
            "interval": [float(n) for n in np.quantile(replicates, [.025, .975])]}


def _aggregate(track, replies, expected):
    by_group = {}
    by_method = {}
    by_condition = {}
    for item in replies:
        by_group.setdefault(item["group"], {}).update(item["metrics"])
        for name, metrics in item["metrics"].items():
            by_method.setdefault(name, []).append(metrics)
            if track == "event":
                by_condition.setdefault(item["mechanism"], {}).setdefault(name, []).append(metrics)
    summary = {"registered_packets": expected, "verified_packets": len(replies),
               "model": MODEL, "effort": EFFORT, "incremental_usd": 0, "by_arm": {}}
    if track == "event":
        names = ("direct", "versioned", "phase_ignored")
        for name in names:
            rows = by_method.get(name, [])
            counts = Counter()
            for row in rows:
                counts.update({key: row["records"][key] for key in ("tp", "fp", "fn")})
            values = [r["records"]["f1"] for r in rows if r["records"]["f1"] is not None]
            summary["by_arm"][name] = {"groups": len(rows), "micro": prf(counts["tp"], counts["fp"], counts["fn"]),
                "macro_f1": float(np.mean(values)) if values else None,
                "unsupported_field_values": sum(r["assertions_without_correct_field_witness"] for r in rows),
                "invalid_records": sum(r["format"]["invalid_records"] for r in rows),
                "fields": {field: prf(*(sum(r["fields"][field][k] for r in rows) for k in ("tp", "fp", "fn")))
                           for field in ("title", "time", "venue", "state")}}
        for arm in ("versioned", "phase_ignored"):
            differences = []
            for items in by_group.values():
                if arm in items and "direct" in items:
                    a, b = items[arm]["records"]["f1"], items["direct"]["records"]["f1"]
                    if a is not None or b is not None:
                        differences.append((a or 0) - (b or 0))
            summary[f"{arm}_minus_direct"] = _paired(differences)
        summary["by_mechanism"] = {
            mechanism: {arm: {
                "groups": len(rows),
                "micro": prf(*(sum(r["records"][k] for r in rows) for k in ("tp", "fp", "fn"))),
            } for arm, rows in arms.items()} for mechanism, arms in by_condition.items()
        }
    else:
        for arm, rows in by_method.items():
            totals = Counter()
            for row in rows:
                for metrics in row["by_structure"].values():
                    totals.update({key: metrics[key] for key in ("tp", "fp", "fn")})
            summary["by_arm"][arm] = {"groups": len(rows), "micro": prf(totals["tp"], totals["fp"], totals["fn"]),
                                      "format_errors": sum(r["invalid_records"] for r in rows)}
        complete = [row for row in by_group.values() if len(row) == 4]
        for structure in ("complement", "single", "duplicate", "irrelevant"):
            differences = []
            for arms in complete:
                val = lambda view: arms[view]["by_structure"][structure]["tp"]
                differences.append(val("L1W1") - val("L0W1") - val("L1W0") + val("L0W0"))
            summary[f"{structure}_link_by_work"] = _paired(differences)
    return summary


def controller_receipt(outcome, paths, model_submissions=0, **fields):
    target = os.getenv("SPI_STUDY_RECEIPT")
    if target:
        save(target, {"stage": os.environ["SPI_STUDY_STAGE"], "attempt": int(os.environ["SPI_STUDY_ATTEMPT"]),
                      "outcome": outcome, "evidence": [str(p.relative_to(ROOT)) for p in paths],
                      "model_submissions": model_submissions, **fields})


def run(track, offline):
    jobs = list(stages(track))
    _seal(track, jobs)
    cli = os.getenv("SPI_STUDY_READER_CLI")
    supplied = int(os.getenv("SPI_STUDY_MAX_MODEL_SUBMISSIONS", "0"))
    submitted = 0
    failures = 0
    pause_path = Path(os.getenv("SPI_STUDY_PAUSE_FILE", BASE / "pause.json"))
    deadline = time.monotonic() + int(os.getenv("SPI_STUDY_MODEL_SECONDS", "7200"))
    recent_quota = any(time.time() - p.stat().st_mtime < 120 and load(p).get("quota_signal") for
                       p in BASE.glob("*/*/*/last_failure.json"))
    replies = []
    for job in jobs:
        nonce, arm = job[:2]
        path = BASE / track / nonce / arm
        if (path / "receipt.json").exists():
            accepted, _ = _job(path, job, track, cli, deadline, pause_path, False)
            replies.append(accepted)
        elif cli and not offline and not recent_quota and not pause_path.exists() and failures < 2 and time.monotonic() < deadline:
            accepted, added = _job(path, job, track, cli, deadline, pause_path, submitted < supplied)
            submitted += added
            if accepted:
                replies.append(accepted)
            elif (path / "last_failure.json").is_file():
                failures += 1
                if load(path / "last_failure.json")["quota_signal"]:
                    failures = 2
    path = EVIDENCE / f"{track}_development.json"
    summary = _aggregate(track, replies, len(jobs))
    save(path, summary)
    if len(replies) == len(jobs):
        outcome = "BATCH_COMPLETE"
    else:
        outcome = "USER_PAUSED" if pause_path.exists() else "RESOURCE_BLOCKED"
    receipt_path = os.getenv("SPI_STUDY_RECEIPT")
    if receipt_path:
        path = Path(receipt_path).with_suffix(".evidence.json")
        save(path, summary)
        controller_receipt(outcome, [path], submitted, detail={"accepted": len(replies), "expected": len(jobs),
                            "failures": failures, "recent_shared_quota_signal": recent_quota})
    print(f"{track}: {len(replies)}/{len(jobs)} verified packets; {submitted} new application requests", flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", choices=("event", "source"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    run(args.track, args.offline)
