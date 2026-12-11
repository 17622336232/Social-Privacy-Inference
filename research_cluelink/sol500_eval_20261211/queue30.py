#!/usr/bin/env python3
"""Read-only experiment inventory plus a replaceable operator snapshot.

No model calls, labels, prompt edits or queue expansion. An input without a
sealed receipt is pending even when a worker has already returned a raw file.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def inventory(run):
    scope = read(run / "registry/scope.json")
    result = {"updated_at": datetime.now(timezone.utc).isoformat(), "arms": {}}
    for arm in ("Discovery", "Relation30", "NoType", "NoRelation"):
        planned = scope["development_targets"] if arm == "Discovery" else scope["targets"] if arm == "Relation30" else scope["control_targets"]
        done, returned, dispatched, ready, unprepared = [], [], [], [], []
        for target in planned:
            raw = run / "raw" / target / arm / "single"
            if (run / "sealed" / target / arm / "single/receipt.json").exists():
                done.append(target)
            elif (raw / "incoming.json").exists():
                returned.append(target)
            elif (raw / "dispatch_receipt.json").exists():
                dispatched.append(target)
            elif (run / "prompts" / target / arm / "single/job.json").exists():
                ready.append(target)
            else:
                unprepared.append(target)
        result["arms"][arm] = {"planned_n": len(planned), "sealed_n": len(done), "pending_n": len(planned)-len(done),
            "sealed_targets": done, "returned_unsealed": returned,
            "dispatched_without_return": dispatched, "ready_undispatched": ready,
            "not_prepared": unprepared}
    result["types_frozen"] = (run / "types/freeze.json").exists()
    if result["types_frozen"]:
        freeze = read(run / "types/freeze.json")
        result["type_count"] = freeze["type_count"]
        result["types_sha256"] = freeze["types_sha256"]
    (run / "operator/LIVE_STATE.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    return {"types_frozen": result["types_frozen"], "arms": {a: {k: v for k, v in r.items() if k not in {"sealed_targets", "not_prepared", "ready_undispatched"}} | {"next_ready": r["ready_undispatched"][:3]} for a, r in result["arms"].items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(inventory(parser.parse_args().run), ensure_ascii=False))
