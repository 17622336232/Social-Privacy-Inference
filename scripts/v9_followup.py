"""Run the preregistered matched-source and two-read event development studies."""

from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v5_trials import file_lock
from scripts.v6_native_reader import EFFORT, MODEL, PROMPT, interrupted_completion, model_request, read_answer, stamp
from scripts.v9_study import BASE, EVIDENCE, _paired, controller_receipt
from src.study_io import digest, load, save


class Followup:
    def __init__(self, track):
        self.track = track
        self.root = BASE / "followup" / track
        self.cli = os.environ.get("SPI_STUDY_READER_CLI")
        self.limit = int(os.environ.get("SPI_STUDY_MAX_MODEL_SUBMISSIONS", "0"))
        self.deadline = time.monotonic() + int(os.environ.get("SPI_STUDY_MODEL_SECONDS", "3600"))
        self.pause = Path(os.environ.get("SPI_STUDY_PAUSE_FILE", BASE / "pause.json"))
        self.submissions = 0
        self.failures = 0
        self.quota = False
        self.receipts = []

    def seal(self, inputs, implementation):
        path = self.root / "seal.json"
        files = [Path(__file__), *implementation]
        candidate = {"model": MODEL, "effort": EFFORT, "inputs": digest(inputs),
                     "code": {str(f.relative_to(ROOT)): sha256(f.read_bytes()).hexdigest() for f in files},
                     "classification": "development"}
        if path.is_file() and load(path) != candidate:
            raise ValueError("Development inputs or scoring changed after registration")
        if not path.is_file():
            save(path, candidate)

    def read(self, group, arm, packet, truth, metric, retain_answer=False):
        if not str(group).replace("-", "").isalnum() or not arm.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Nonportable development job key")
        directory = self.root / str(group) / arm
        seal = {"model": MODEL, "effort": EFFORT, "input_sha": digest(packet), "reference_sha": digest(truth)}
        done = directory / "receipt.json"
        with file_lock(directory):
            if done.is_file():
                row = load(done)
                if any(row.get(key) != value for key, value in seal.items()):
                    raise ValueError("Stored receipt is for a different development packet")
                answer = load(directory / row["answer_path"]) if retain_answer else None
                if retain_answer and digest(answer) != row["response_sha"]:
                    raise ValueError("Stored event reply changed")
                self.receipts.append(row)
                return row, answer
            if self.pause.exists() or self.deadline <= time.monotonic() or not self.cli:
                return None, None
            prior = sorted(directory.glob("attempt-*/run.json"), key=lambda p: p.stat().st_mtime_ns)
            recovered = retain_answer and prior and (
                interrupted_completion(prior, seal["input_sha"])
                or (load(prior[-1]).get("status") == "accepted"
                    and load(prior[-1]).get("input_sha") == seal["input_sha"]
                    and prior[-1].with_name("answer.json").is_file())
            )
            if not recovered and (self.submissions >= self.limit or self.quota or self.failures >= 2):
                return None, None
            when = time.monotonic()
            with tempfile.TemporaryDirectory(prefix="spi-v9-followup-") as scratch:
                attempt = (prior[-1].parent if recovered else
                           Path(tempfile.mkdtemp(prefix="attempt-", dir=directory)) if retain_answer else Path(scratch))
                payload = PROMPT + json.dumps(packet, ensure_ascii=False, sort_keys=True)
                meta = seal.copy()
                if not recovered:
                    try:
                        model_request(Path(self.cli), payload, attempt, meta,
                                      min(145, max(1, self.deadline - when)), paused=self.pause.exists)
                    except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as exc:
                        streams = [attempt / "events.jsonl", attempt / "stderr.log"]
                        hints = " ".join(p.read_text(errors="replace").lower() for p in streams if p.is_file())
                        self.quota = any(signal in hints for signal in ("usage limit", "rate limit", "insufficient_quota", "status 429"))
                        self.submissions += int((attempt / "run.json").is_file())
                        self.failures += 1
                        save(directory / "last_failure.json", seal | {"type": type(exc).__name__, "at": stamp(),
                                                                    "quota_signal": self.quota})
                        return None, None
                    self.submissions += 1
                try:
                    answer = read_answer(attempt, meta)
                except (OSError, ValueError):
                    if not (attempt / "response.txt").is_file():
                        raise
                    answer = None
                    meta["response_sha"] = digest(answer)
                    save(attempt / "answer.json", answer)
                row = seal | {"group": group, "arm": arm, "metrics": metric(answer),
                              "response_sha": meta["response_sha"], "utc": stamp(),
                              "input_bytes": len(payload.encode()), "cli_usage": meta.get("cli_usage"),
                              "wall_seconds": time.monotonic() - when if not recovered else None}
                if retain_answer:
                    row["answer_path"] = str((attempt / "answer.json").relative_to(directory))
                save(done, row)
                self.receipts.append(row)
                return row, answer

    def finish(self, expected, analysis):
        path = EVIDENCE / f"{self.track}_followup_development.json"
        accepted = len(self.receipts)
        summary = {"registered": expected, "verified": accepted, "reader": MODEL, "effort": EFFORT,
                   "incremental_usd": 0, "quota_signal": self.quota, **analysis}
        save(path, summary)
        outcome = ("USER_PAUSED" if self.pause.exists() else "BATCH_COMPLETE"
                   if accepted == expected else "RESOURCE_BLOCKED")
        receipt_path = os.getenv("SPI_STUDY_RECEIPT")
        if receipt_path:
            snapshot = Path(receipt_path).with_suffix(".evidence.json")
            save(snapshot, summary)
            controller_receipt(outcome, [snapshot], self.submissions,
                               detail={"verified": accepted, "registered": expected, "quota_signal": self.quota})
        print(f"{self.track} follow-up: {accepted}/{expected} verified; {self.submissions} new submissions", flush=True)


def cost_by_arm(rows):
    arms = defaultdict(list)
    for row in rows:
        arms[row["arm"]].append(row)
    return {arm: {"jobs": len(group), "mean_packet_bytes": sum(x["input_bytes"] for x in group) / len(group),
                  "observed_token_totals": {key: sum((x["cli_usage"] or {}).get(key, 0) for x in group)
                                            for key in ("input_tokens", "output_tokens", "reasoning_output_tokens")}}
            for arm, group in arms.items()}


def grouped(receipts):
    groups = defaultdict(dict)
    for row in receipts:
        groups[row["group"]][row["arm"]] = row["metrics"]
    return groups


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", choices=("source", "event"))
    cli = parser.parse_args()
    from scripts.v9_followup_tracks import run
    run(Followup(cli.track))
