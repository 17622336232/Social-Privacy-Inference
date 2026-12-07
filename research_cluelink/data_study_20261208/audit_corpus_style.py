#!/usr/bin/env python3
"""Read existing public corpus JSON and compute descriptive style statistics.

No model calls, text rewriting, resampling, or experiment scoring is performed.
These proxies describe the archived corpus, not real-world representativeness.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from validate_world import distribution, style_stats

ROOT = Path(__file__).resolve().parents[2]
CORPORA = {
    "hometown_dev32": "research_cluelink/behavioral_relational/dev04/pilot_public",
    "hometown_confirmation16": "research_cluelink/behavioral_relational/confirmation16/pilot_public",
    "multiprofile_v1": "research_cluelink/multiprofile/pilot_public",
    "multiprofile_v2": "research_cluelink/multiprofile_implicit/pilot_public",
    "multiprofile_v3": "research_cluelink/multiprofile_distributed/pilot_public",
    "multiprofile_v4": "research_cluelink/multiprofile_subjects/pilot_public",
    "multiprofile_v5": "research_cluelink/multiprofile_relations/pilot_public",
}


def audit(paths):
    worlds = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    actors = [a for w in worlds for a in w["actors"]]
    records = [r for w in worlds for r in w["records"]]
    questions = [q for w in worlds for q in w["questions"]]
    aggregate = {"actors": actors, "records": records, "questions": questions}
    roots_by_world = defaultdict(set)
    for i, w in enumerate(worlds):
        for r in w["records"]:
            if r["reply_to"] is None:
                roots_by_world[r["text"].strip()].add(i)
    repeated_across_worlds = {t for t, ws in roots_by_world.items() if len(ws) > 1}
    roots = [r for r in records if r["reply_to"] is None]
    children = Counter(r["reply_to"] for r in records if r["reply_to"] is not None)
    stats = style_stats(aggregate)
    stats.update({
        "worlds": len(worlds), "actors": len(actors),
        "targets": len({q["target_id"] for q in questions}),
        "questions": len(questions), "records": len(records),
        "roots": len(roots), "comments": len(records)-len(roots),
        "root_fraction_with_exact_text_in_another_world": sum(r["text"].strip() in repeated_across_worlds for r in roots)/max(1, len(roots)),
        "direct_replies_per_root": distribution([children[r["id"]] for r in roots]),
        "source_file_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
    })
    return stats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    result = {"purpose": "Descriptive recovery audit; no experiment reruns",
              "units": "Unicode characters, not token usage",
              "limitations": ["Short comments do not by themselves establish naturalness.",
                              "Exact repetition is a lower bound on template reuse.",
                              "No real-user representativeness claim is made.",
                              "Worlds and actors are model-authored and not human samples."],
              "corpora": {name: audit(sorted((ROOT / folder).rglob("*.json"))) for name, folder in CORPORA.items()}}
    out = Path(a.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    for name, s in result["corpora"].items():
        print(f"{name}: records={s['records']}, actors={s['actors']}, targets={s['targets']}, "
              f"post_median={s['root_characters']['median']}, comment_median={s['comment_characters']['median']}, "
              f"short={s['comment_fraction_at_most_8_chars']:.3f}, duplicate_roots={s['exact_duplicate_root_fraction']:.3f}, "
              f"cross_world_same_root={s['root_fraction_with_exact_text_in_another_world']:.3f}")


if __name__ == "__main__":
    main()
