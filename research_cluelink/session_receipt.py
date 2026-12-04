#!/usr/bin/env python3
"""Hash already-executed session artifacts; this does not call or certify a model."""
import argparse, hashlib, json
from datetime import datetime, timezone
from pathlib import Path

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "receipt", "execution-id", "model", "reasoning"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--runner", default="fresh isolated logged-in model session")
    args = p.parse_args()
    target = Path(args.receipt)
    if target.exists():
        raise SystemExit("Receipt exists: preserve the original execution record.")
    def sha(name):
        return hashlib.sha256(Path(name).read_bytes()).hexdigest()
    data = {
        "execution_id": args.execution_id,
        "runner": args.runner,
        "configured_model": args.model,
        "reasoning_effort": args.reasoning,
        "fresh_context": True,
        "input_sha256": sha(args.input),
        "output_sha256": sha(args.output),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "receipt_scope": "Hashes and caller-declared actual execution metadata; not independent proof of model execution.",
        "tokens": None
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)

if __name__ == "__main__":
    main()

