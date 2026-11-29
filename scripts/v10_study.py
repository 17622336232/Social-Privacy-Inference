"""Retain synthetic V10 packets and answers using the registered subscription reader."""

from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v9_followup import Followup
from scripts.v9_study import controller_receipt
from scripts.v6_native_reader import EFFORT, MODEL
from src.study_io import save


LOCAL = ROOT / "artifacts/local/v10"
RESULTS = ROOT / "artifacts/paper/v10"
RESEARCH = ROOT / "research/trace_v10"


class StudyReader(Followup):
    def __init__(self, track):
        super().__init__(track)
        self.root = LOCAL / track
        self.pause = Path(os.environ.get("SPI_STUDY_PAUSE_FILE", LOCAL / "pause.json"))

    def run_packet(self, group, arm, packet, reference, score):
        directory = self.root / str(group) / arm
        snapshot = directory / "input.json"
        if snapshot.is_file():
            from src.study_io import load
            if load(snapshot) != packet:
                raise ValueError(f"Changed reader packet: {group}/{arm}")
        else:
            save(snapshot, packet)
        return self.read(group, arm, packet, reference, score, retain_answer=True)

    def finish(self, expected, analysis):
        path = RESULTS / f"{self.track}.json"
        result = {"registered": expected, "verified": len(self.receipts), "reader": MODEL, "effort": EFFORT,
                  "incremental_usd": 0, "quota_signal": self.quota, **analysis}
        save(path, result)
        outcome = ("USER_PAUSED" if self.pause.exists() else "RESOURCE_BLOCKED"
                   if len(self.receipts) < expected else "BATCH_COMPLETE")
        if os.getenv("SPI_STUDY_RECEIPT"):
            frozen = Path(os.environ["SPI_STUDY_RECEIPT"]).with_suffix(".evidence.json")
            save(frozen, result)
            controller_receipt(outcome, [frozen], self.submissions,
                               detail={k: result[k] for k in ("registered", "verified", "quota_signal")})
        print(f"{self.track}: {len(self.receipts)}/{expected} received, {self.submissions} new calls", flush=True)
