"""Evidence requirements for deciding whether an independent test may start."""
import hashlib
from pathlib import Path
from .study_io import load,save

def review(art):
    art=Path(art)
    decision=[]
    def evidence(gate, path, predicate, description):
        file=art/path
        passed=False
        if file.is_file():
            try: passed=bool(predicate(load(file)))
            except (ValueError,KeyError,TypeError,ZeroDivisionError):pass
        decision.append({"gate":gate,"requirement":description,"evidence":str(path) if file.is_file() else None,
                         "sha256":hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None,
                         "result":"PASS" if passed else "FAIL"})
    def meets_quota(r):
        return (r["versioned_independent_groups"]>=24 and r["reachable_external"]>=12 and
                r["cross_author_required"]>=8 and r["clear_negatives"]>=8 and r["unknown_or_no_increment"]>=6 and
                r["independent_QA"] and r["distributions_separate"] and r["real_four_group_loop_passed"])
    def reader(r):
        return (r["real_requests"]>0 and r["confirmed_model_id"] and r["positive_groups"]>=2 and
                r["legal_violations"]==0 and r["hidden_leaks"]==0 and r["citation_precision"]>=0.90 and
                r["clear_supported_recall"]>=0.80 and r["structured_fraction"]>=0.95 and r["terminal_failure_fraction"]<=0.10 and
                r["negatives_and_abstentions_accounted"] and r["assertions"]>1)
    def compar(r):
        return (r["equal_budget_strong_direct_agent"] and r["fixed_material_alignment"] and r["real_BQ_labels"] and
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
    evidence("G4","pilot/repair_gate_evidence.json",lambda r:r["scientific_decision"]=="confirm" and
             r["documented_effect_or_tradeoff"] and r["all_dev_versions_retained"],"预登记开发修复及确认价值")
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
         "test_jobs_dispatched_by_review":0}
    save(art/"gates/formal_launch_review.json",res)
    return res
