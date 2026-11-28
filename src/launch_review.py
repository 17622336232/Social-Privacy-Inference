"""Evidence requirements for deciding whether an independent test may start."""
import hashlib
from pathlib import Path
from .study_io import load,save

def evidence_file_matches(art, record):
    if not isinstance(record,dict) or not record.get("path") or not record.get("sha256"):
        return False
    root=Path(art).resolve()
    path=(root/record["path"]).resolve()
    return path.is_relative_to(root) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==record["sha256"]


def synthetic_quality(art, quality):
    # The human-review ledger is intentionally orthogonal to this synthetic-data gate.
    if not isinstance(quality,dict):
        return False
    packets=quality.get("packets",[])
    if not packets or not quality.get("program_checks_passed") or not quality.get("disputes_retained"):
        return False
    if not evidence_file_matches(art,quality.get("program_record")):
        return False
    required=quality.get("required_input_hashes",[])
    if not required or len(set(required))!=len(required) or sorted(required)!=sorted(p.get("input_sha","") for p in packets):
        return False
    for packet in packets:
        reviews=packet.get("reviewers",[])
        if len(reviews)<2 or any(not isinstance(r.get("session_id"),str) or not r["session_id"] for r in reviews):
            return False
        if len({r["session_id"] for r in reviews})!=len(reviews) or len({r.get("path") for r in reviews})!=len(reviews):
            return False
        if not packet.get("input_sha") or packet.get("disposition") not in ("agreed","disputed","mixed"):
            return False
        if any(r.get("blind_to_predictions") is not True or r.get("model")!="gpt-6.1-terra" or
               r.get("input_sha")!=packet["input_sha"] or not evidence_file_matches(art,r) for r in reviews):
            return False
    return True


def search_choice_supported(art, comparison):
    if comparison.get("selected_search") not in ("frozen_A", "registered_alternative"):
        return comparison.get("real_BQ_labels") is True
    if comparison.get("selected_search")=="registered_alternative":
        record=comparison.get("selection_record")
        if not evidence_file_matches(art,record):return False
        selected=load(Path(art)/record["path"])
        return (selected.get("training")=="none" and selected.get("no_learning_advantage_claim") is True
                and selected.get("all_dev_versions_retained") is True
                and all(evidence_file_matches(art,selected.get(k)) for k in
                        ("method_spec","development_comparison","cost_record","selection_rule")))
    ref=comparison.get("frozen_decision_record")
    if not evidence_file_matches(art,ref):
        return False
    diagnosis=load(Path(art)/ref["path"])
    return (diagnosis.get("decision")=="DEFER_TRAINING" and diagnosis.get("groups",0)>=4 and
            diagnosis.get("evaluated_branches",0)>=2 and diagnosis.get("scored_all_registered") is True and
            diagnosis.get("real_reader_responses",0)>0 and diagnosis.get("no_learning_advantage_claim") is True and
            diagnosis.get("preregistered_rule") and evidence_file_matches(art,diagnosis.get("trace_record")))


def review(art):
    art=Path(art)
    decision=[]
    def evidence(gate, path, predicate, description):
        file=art/path
        passed=False
        if file.is_file():
            try: passed=bool(predicate(load(file)))
            except (ValueError,KeyError,TypeError,ZeroDivisionError,OSError):pass
        decision.append({"gate":gate,"requirement":description,"evidence":str(path) if file.is_file() else None,
                         "sha256":hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None,
                         "result":"PASS" if passed else "FAIL"})
    def meets_quota(r):
        return (r["versioned_independent_groups"]>=24 and r["reachable_external"]>=12 and
                r["cross_author_required"]>=8 and r["clear_negatives"]>=8 and r["unknown_or_no_increment"]>=6 and
                synthetic_quality(art,r.get("synthetic_QA")) and r["distributions_separate"] and r["real_four_group_loop_passed"])
    def reader(r):
        return (r["real_requests"]>0 and r["confirmed_model_id"] and r["positive_groups"]>=2 and
                r["legal_violations"]==0 and r["hidden_leaks"]==0 and r["citation_precision"]>=0.90 and
                r["clear_supported_recall"]>=0.80 and r["structured_fraction"]>=0.95 and r["terminal_failure_fraction"]<=0.10 and
                r["negatives_and_abstentions_accounted"] and r["assertions"]>1)
    def compar(r):
        return (r["equal_budget_strong_direct_agent"] and r["fixed_material_alignment"] and search_choice_supported(art,r) and
                r["end_to_end_paired"] and r["logical_and_physical_costs"] and r["no_test_used_for_selection"])
    def locked(r):
        for rel in ("protocol_lock.json","test_manifest.json"):
            p=art/rel
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=r["dependencies"][rel]:return False
        manifest=load(art/"test_manifest.json")
        return (r["test_group_count"]==len(manifest["groups"])>0 and
             len(set(manifest["groups"]))==len(manifest["groups"]) and
             not set(manifest["groups"])&set(r["development_and_train_groups"]) and
             r["protocol_locked_at"]<r["test_manifest_built_at"]<=r["evaluation_locked_at"] and
             r["method_config_sha"] and r["score_config_sha"] and r["model_version"] and r["test_N_justified"])
    evidence("G0","gates/implementation_audit.json",lambda r:r["implementation_inspected"],"实现与论文主张逐项审计")
    evidence("G1","new_protocol_smoke_report.json",lambda r:r["pass"] and len(r["groups"])==8,"新版8组导航、引用与恢复")
    evidence("G1","pilot/mechanism_gate_evidence.json",meets_quota,"分层机会、独立核验、4组闭环及24组机制审计")
    evidence("G2","gates/solver_fixed_cases.json",lambda r:r["passed"],"局部固定因子与穷举最优/反解释相符")
    evidence("G2","pilot/reader_gate_evidence.json",reader,"同一真实强模型读充分材料，报告服务、误断言、引用及覆盖")
    evidence("G3","pilot/comparison_gate_evidence.json",compar,"来源搜索、同材料对齐及完整强 GPT 配对")
    def confirmation_value(r):
        if not r["all_dev_versions_retained"]:return False
        if r["scientific_decision"]=="confirm":return r["documented_effect_or_tradeoff"]
        return (r["scientific_decision"]=="confirm_measurement" and
                all(evidence_file_matches(art,r.get(k)) for k in
                    ("registered_estimand","development_precision","source_sampling_protocol")))
    evidence("G4","pilot/repair_gate_evidence.json",confirmation_value,"预登记开发修复及确认价值")
    evidence("G5","pilot/full_workload.json",lambda r:r["measured_rate"]>0 and r["estimated_hours"]<=r["authorized_hours"] and
             r["incremental_usd"]==0 and r["no_paid_credits"] and r["request_bound"]>0,"执行实测、零新增费用及工作量上限")
    evidence("G5","freeze_manifest.json",locked,"真实冻结记录、独立组名单与评分版本")
    def raw_valid():
        # Every scientific summary also needs actual per-sample evidence files with matching digests.
        for name in ("mechanism_gate_evidence","reader_gate_evidence","comparison_gate_evidence","repair_gate_evidence"):
            f=art/"pilot"/(name+".json")
            if not f.is_file():return False
            refs=load(f).get("raw_evidence",{})
            if not refs:return False
            for rel,sha in refs.items():
                p=(art/rel).resolve()
                if not p.is_relative_to(art.resolve()) or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:return False
        return True
    allowed=all(row["result"]=="PASS" for row in decision) and raw_valid()
    res={"launch_allowed":allowed,"checks":decision,"reason":"Required development and freeze evidence checked at invocation",
         "human_check_required_for_synthetic":False,"human_review_status":load(art/"pilot/human_status.json")["status"] if (art/"pilot/human_status.json").is_file() else "HUMAN_VALIDATION_PENDING","test_jobs_dispatched_by_review":0}
    save(art/"gates/formal_launch_review.json",res)
    return res
