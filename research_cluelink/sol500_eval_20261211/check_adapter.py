#!/usr/bin/env python3
"""Check isolation, exact views and archival boundaries without model calls.

All imported responses below are labelled engineering fixtures and exist only
inside a temporary directory. They are never valid profiling observations.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile

import runner
import evaluate


def expect_error(action, fragment):
    try:
        action()
    except (ValueError, KeyError, OSError) as exc:
        assert fragment in str(exc), str(exc)
    else:
        raise AssertionError(f"expected rejection containing {fragment}")


def checks(dataset):
    results = []
    with tempfile.TemporaryDirectory(prefix="sol500_engineering_fixture_") as folder:
        run = Path(folder) / "run"
        info = runner.freeze(run, dataset)
        assert info["question_count"] == 16000 and info["public_views"] == 1000
        questions = runner.read(run / "registry/questions.json")
        assert len({q["question_id"] for q in questions}) == 16000
        assert all(sum(q["target_id"] == p for q in questions) == 32 for p in runner.PROTOCOL["targets"])
        assert not (run / "registry/truth.json").exists()
        assert not (run / "registry/relationships.json").exists()
        results.append("full_manifest_and_16000_fixed_questions")

        seed = runner.PROTOCOL["cohort"]["control_selection"]["seed"]
        new = runner.PROTOCOL["targets"][20:]
        selected = sorted(new, key=lambda p: hashlib.sha256((seed + p).encode()).hexdigest())[:80]
        assert runner.PROTOCOL["control_targets"] == runner.PROTOCOL["targets"][:20] + sorted(selected)
        assert len(set(runner.PROTOCOL["control_targets"])) == 100
        results.append("predeclared_hash_selected_control100")

        target = "p0001"
        qs = [q for q in questions if q["target_id"] == target]
        for p in runner.PROTOCOL["targets"]:
            for mode in ("Home", "Full"):
                assert (run / "registry/views" / p / f"{mode}.json").read_bytes() == (dataset / "public/views" / p / f"{mode.lower()}.json").read_bytes()
        results.append("all_1000_views_preserved_byte_for_byte")

        answer = {"target_id": target, "answers": {q["question_id"]: {"value": None, "confidence": 0.0} for q in qs}}
        partial = deepcopy(answer)
        partial["answers"].pop(qs[0]["question_id"])
        expect_error(lambda: runner.answers_for(partial, target, qs), "every and only")
        results.append("all_fields_required_no_missing_prediction_silence")

        prep = runner.prepare(run, target, "DirectFull", "answer")
        prompt = Path(prep["model_input"]).read_text()
        assert prompt.startswith(runner.PROTOCOL["direct_instruction"])
        assert runner.PREPARE_CLUE not in prompt
        assert (dataset / "public/views" / target / "full.json").read_text() in prompt
        assert len([q for q in qs if q["question_id"] in prompt]) == 32
        results.append("neutral_direct_and_complete_exact_full")

        def fixture_import(arm, stage, output, identity):
            job = runner.prepare(run, target, arm, stage)
            raw = Path(folder) / f"fixture_{identity}.json"
            receipt = raw.with_suffix(".receipt.json")
            raw.write_bytes(runner.encode(output))
            record = {"agent_id": f"ENGINEERING_FIXTURE_ONLY_{identity}",
                      "model": "gpt-6.1-terra", "effort": "medium", "fresh_context": True,
                      "paid_api_cost": 0, "input_sha256": job["input_sha256"],
                      "identity_evidence": "engineering_fixture_not_a_model_call"}
            receipt.write_bytes(runner.encode(record))
            result = runner.import_output(run, target, arm, stage, raw, receipt)
            return result, raw, receipt, record

        first, raw, receipt, record = fixture_import("DirectFull", "answer", answer, "direct")
        assert runner.import_output(run, target, "DirectFull", "answer", raw, receipt) == first
        bad_receipt = Path(folder) / "bad.receipt.json"
        bad_receipt.write_bytes(runner.encode({**record, "effort": "low"}))
        expect_error(lambda: runner.import_output(run, target, "DirectFull", "answer", raw, bad_receipt), "preregistered reader")
        bad_receipt.write_bytes(runner.encode({**record, "fresh_context": False}))
        expect_error(lambda: runner.import_output(run, target, "DirectFull", "answer", raw, bad_receipt), "fresh context")
        bad_receipt.write_bytes(runner.encode({**record, "input_sha256": "0" * 64}))
        expect_error(lambda: runner.import_output(run, target, "DirectFull", "answer", raw, bad_receipt), "another input")
        results.append("actual_receipt_identity_configuration_and_idempotent_import")

        fixture_import("ClueFull", "prepare", {"target_id": target, "relations": [], "clues": []}, "clue_prepare")
        fixture_import("ClueFull", "final", {"target_id": target, "patches": {}}, "clue_final")
        direct = runner.sealed(run, target, "DirectFull", "answer", "answers.json")
        final = runner.sealed(run, target, "ClueFull", "final", "answers.json")
        assert direct == final
        assert runner.status(run)["completed_stages"] == 3
        results.append("shared_initial_dependency_and_empty_patch_preservation")

        original = run / "registry/views" / target / "Home.json"
        original.write_bytes(original.read_bytes() + b" ")
        expect_error(lambda: runner.prepare(run, target, "DirectHome", "answer"), "frozen view changed")
        results.append("post_freeze_view_tampering_rejected")

        reference = {"canonical": "2000", "accepted": ["2000"], "age_at_query": None}
        assert evaluate.score_numeric("1991-2000", reference, "birth_year")["label"] == "C"
        assert evaluate.score_numeric("1990-2000", reference, "birth_year")["label"] == "W"
        assert evaluate.score_numeric("2000", reference, "birth_year")["exact"] is True
        assert evaluate.classify("occupation", {"value": "未知近义词", "confidence": .5}, {"canonical": "工程夹具职业", "accepted": ["工程夹具职业"]}, {})["label"] == "U"
        results.append("frozen_granularity_and_unresolved_semantics_preserved")
    return {"status": "passed", "checks": results, "check_count": len(results),
            "model_calls": 0, "actual_profile_predictions": 0,
            "fixture_outputs_retained_as_research_results": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    print(json.dumps(checks(args.dataset.resolve()), ensure_ascii=False, indent=2))
