"""Lifecycle for full-report experiments. Predictors see only worker packets.

Offline operation still builds permitted graphs, scores sealed receipts, freezes
eligible decisions, and renders tables. Native workers fulfil the ready jobs
returned by this controller; incomplete jobs never count as finished work.
"""
import csv
import fcntl
import hashlib
import io
import math
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path

from scipy.stats import t
from src.study_io import canonical, digest, load, put, save

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
REG = ART / "gates/versions/v4"
WORK = ART / "local/v4"
PAPER = ART / "paper/v4"
STUDY = "full-fact-report-v4"
DECISION = REG / "development_decision.json"
LOCK = REG / "freeze.json"
REQUIRED = {"self", "full", "generic", "relation", "autoprofiler", "argus", "method", "ablation", "method_full", "ablation_full"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def relative(path):
    return str(Path(path).relative_to(ROOT))


def freeze_inputs():
    files = [REG / "test_design.json", DECISION]
    for base in (ROOT / "src", ROOT / "scripts"):
        files.extend(p for p in base.glob("v4*.py") if p.name != "v4_queue.py")
    files.extend(REG.glob("*.md"))
    return {relative(p): sha(p) for p in sorted(set(files))}


def assert_index_allowed(split, index):
    """Guard actual creation of an independent test group."""
    if split == "test":
        frozen = validate_lock()
        if type(index) is not int or index not in frozen["test_indices"]:
            raise ValueError("test index not in frozen sample")
    elif not re.fullmatch(r"dev(?:[2-9][0-9]*)?", split) or type(index) is not int or index < 0:
        raise ValueError("unknown or invalid development group index")


def validate_lock():
    if not LOCK.is_file():
        raise ValueError("v4 test requires a frozen protocol")
    rec = load(LOCK)
    if rec.get("study") != STUDY or rec.get("phase") != "frozen_before_test_generation":
        raise ValueError("wrong freeze protocol")
    actual_hashes = {k: sha(ROOT / k) for k in rec["method_hashes"]}
    if actual_hashes != rec["method_hashes"]:
        raise ValueError("frozen method, protocol or scoring implementation changed")
    if rec["test_indices"] != list(range(rec["size"]["n"])) or rec["size"]["n"] > load(REG/"test_design.json")["sample_rule"]["maximum"]:
        raise ValueError("frozen test sample changed")
    return rec


def verify_test_access(groups=None):
    """Validate the sealed world files and selection before any inference."""
    rec = validate_lock()
    path = WORK / "test/manifest.json"
    if not path.exists():
        raise ValueError("test groups are not sealed")
    manifest = load(path)
    if manifest["freeze_sha256"] != sha(LOCK):
        raise ValueError("test manifest belongs to a different freeze")
    if len(manifest["groups"]) != rec["size"]["n"] or len(set(manifest["groups"])) != len(manifest["groups"]):
        raise ValueError("incorrect independent sample size")
    if set(manifest["groups"]) & set(rec["dev_groups"]):
        raise ValueError("development/test group overlap")
    if groups is not None and not set(groups) <= set(manifest["groups"]):
        raise ValueError("unregistered test group")
    for name, checksum in manifest["files"].items():
        if sha(WORK / "test" / name) != checksum:
            raise ValueError("test material changed: " + name)
    return dict(rec, groups=manifest["groups"], freeze_sha256=manifest["freeze_sha256"])


def planned_n(differences, rule):
    if len(differences) < 2:
        raise ValueError("paired development variance requires multiple groups")
    sd = statistics.stdev(differences)
    scale = max(sd, rule["pilot_sd_floor"])
    lo, hi, step = (int(rule[k]) for k in ("minimum", "maximum", "step"))
    sizes = list(range(lo, hi + 1, step))
    def width(n):
        return float(t.ppf(0.975, n - 1)) * scale / math.sqrt(n)
    n = next((n for n in sizes if width(n) <= rule["half_width"]), hi)
    return {"n": n, "paired_dev_n": len(differences), "paired_dev_sd": sd, "planning_sd": scale,
            "target_half_width": rule["half_width"], "planned_half_width": width(n),
            "cap_limited": width(n) > rule["half_width"], "stratum_design": "alternating balanced indices",
            "scope": "precision planning, no superiority or power criterion"}


def real_branch():
    # A link or past mention is not a locally imported snapshot with a scope.
    ledger = load(ART / "authorization_ledger.json")
    scope = ART / "real_private/consent_scope.json"
    if not scope.is_file():
        if (PAPER/"real_case_followup.md").is_file():
            return {"status":"HISTORICAL_FEASIBILITY_RECORDED","snapshot_imported":False,"case_count_scored":0,"next":"Deferred by owner: retain historical two-condition record; scope and factual confirmation items are in paper/v4/real_case_followup.md."}
        return {"status": "AUTHORIZED_INPUT_UNAVAILABLE", "scope": ledger["research_scope"],
                "snapshot_imported": bool(ledger["real_snapshot_imported"]),
                "next": "Import a consent-scoped, deidentified owner export or independently consented research materials; continue synthetic work."}
    return {"status": "SCOPED_INPUT_REVIEW_READY", "consent_scope_sha256": sha(scope),
            "next": "Check the supplied export against the signed scope before any participant analysis."}


def group_paths(split):
    folder = WORK / split
    paths = sorted((folder / "public").glob("*.json"))
    groups = [load(p)["group"] for p in paths]
    if len(set(groups)) != len(groups) or any(p.stem != g for p,g in zip(paths,groups)):
        raise ValueError("inconsistent group filenames or duplicate identities")
    return groups


def seal_test_worlds(groups):
    rec = validate_lock()
    folder = WORK / "test"
    m = folder / "manifest.json"
    checksums = {}
    for g in groups:
        for side in ("public", "gold"):
            name = side + "/" + g + ".json"
            checksums[name] = sha(folder / name)
    data = dict(study=STUDY, groups=groups, freeze_sha256=sha(LOCK), files=checksums)
    if len(groups) != rec["size"]["n"] or set(groups)&set(rec["dev_groups"]):
        raise ValueError("independent sample does not match frozen group rule")
    if m.exists():
        if load(m)!=data:raise ValueError("refusing to replace a sealed independent sample")
    else: save(m,data)
    return verify_test_access(groups)


def dev_design():
    first = {"split":"dev", "count":load(REG/"test_design.json")["pilot"]["dev_start"]}
    blocks = [first]
    agenda=REG/"development_agenda.json"
    if agenda.is_file():
        for task in load(agenda)["cohorts"]:
            if not re.fullmatch(r"dev(?:[2-9][0-9]*)",task["split"]) or not 1<=task["count"]<=36 or not task.get("hypothesis"):
                raise ValueError("invalid registered development cohort")
            blocks.append(task)
    if len({b["split"] for b in blocks})!=len(blocks):raise ValueError("duplicate registered cohort")
    return blocks


def write_table(path, records):
    fields=list(dict.fromkeys(key for r in records for key in r));buffer=io.StringIO()
    writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator="\n")
    writer.writeheader()
    for r in records:
        writer.writerow({k:canonical(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
    put(path,buffer.getvalue())


def group_rows(summary):
    return summary.get("metric_rows",[])


def decision_evidence(blocks):
    if not DECISION.is_file():
        return None, ["Document method selection, training feasibility and authorized workload using the completed development reports."]
    decision=load(DECISION);issues=[]
    if decision.get("candidate_revision") not in ("original","refined"):
        issues.append("unknown candidate revision")
    if decision.get("candidate")!="method" or decision.get("primary_baseline")!="generic":
        issues.append("primary estimand differs from its preregistration")
    arms=decision.get("method_arms",[])
    if not {"self","full","generic","relation","autoprofiler","argus","method"} <= set(arms) or len(set(arms))!=len(arms):
        issues.append("independent study omits a required main information condition or baseline")
    if decision.get("training_choice") not in ("retain_frozen","trained_module") or not decision.get("training_rationale") or not decision.get("selection_rationale"):
        issues.append("method selection and training evidence missing")
    budget=decision.get("budget",{})
    if (budget.get("model"),budget.get("effort"),budget.get("incremental_usd"))!=("gpt-6.1-terra","medium",0) or not budget.get("capacity_basis"):
        issues.append("included-subscription capacity or common-model configuration missing")
    if load(ART/"authorization_ledger.json")["additional_charges_usd_limit"]!=0:
        issues.append("zero-additional-charge transport required")
    tables={};evidence={};devs=[]
    covered=set()
    for b in blocks:
        split=b["split"];groups=group_paths(split);devs.extend(groups)
        summary_path=WORK/split/"evaluation/summary.json"
        if len(groups)!=b["count"] or not summary_path.exists():
            issues.append(split+" development outcomes incomplete");continue
        summary=load(summary_path)
        if not summary.get("audit_complete") or summary.get("phase")!="scored":
            issues.append(split+" complete preinventory and assertion adjudication required");continue
        records=group_rows(summary);by_arm={}
        for r in records:
            by_arm.setdefault(r["arm"],{})[r["group"]]=r
        complete_arms={m for m,rs in by_arm.items() if set(rs)==set(groups)}
        covered.update(complete_arms)
        tables[split]=by_arm
        evidence[relative(summary_path)]=sha(summary_path)
    if not REQUIRED<=covered:issues.append("development is missing required information conditions, adapters or ablations")
    cohort=decision.get("variance_cohort",blocks[-1]["split"])
    if cohort not in tables:return None,issues+["declared variance cohort lacks scored group-level outputs"]
    try:
        pilot_arm="method_refined" if decision.get("candidate_revision")=="refined" else "method"
        if decision.get("candidate_revision") not in ("refined","original"):
            return None,issues+["unnamed candidate revision"]
        paired=[tables[cohort][pilot_arm][g]["f1"]-tables[cohort]["generic"][g]["f1"] for g in group_paths(cohort)]
        size=planned_n(paired,load(REG/"test_design.json")["sample_rule"])
    except (KeyError,TypeError,ValueError,statistics.StatisticsError) as exc:
        return None,issues+["missing measured paired pilot F1 values: "+str(exc)]
    if budget.get("max_test_groups",0)<size["n"]:issues.append("authorized test capacity below planned sample")
    if issues:return None,issues
    return dict(study=STUDY,phase="frozen_before_test_generation",method_arms=arms,development_evidence=evidence,
                dev_groups=sorted(set(devs)),size=size,test_indices=list(range(size["n"])),method_hashes=freeze_inputs(),
                budget=budget,selection_rationale=decision["selection_rationale"],created_at=utc()),[]


def ensure_worlds(split,count):
    from src.v4_worlds import audit, build
    folder=WORK/split
    proof=folder/"worlds_sealed.json"
    if proof.exists():
        sealed=load(proof)
        if len(sealed["groups"])!=count:raise ValueError("registered sample changed")
        for name,checksum in sealed["files"].items():
            if sha(folder/name)!=checksum:raise ValueError("released world changed: "+name)
        return sealed["groups"]
    groups=[];checksums={};quality=[]
    for index in range(count):
        assert_index_allowed(split,index)
        world,gold=build(split,index);group=world["group"];groups.append(group)
        quality.append(audit(world,gold))
        for side,value in (("public",world),("gold",gold)):
            name=f"{side}/{group}.json";path=folder/name
            if path.exists():
                if load(path)!=value:raise ValueError("material changed during recovery: "+name)
            else:save(path,value)
            checksums[name]=sha(path)
    groups=sorted(groups)
    if len(set(groups))!=count or groups!=sorted(group_paths(split)):
        raise ValueError("extra or duplicate groups in registered cohort")
    save(folder/"quality_program.json",quality)
    save(proof,dict(groups=groups,files=checksums))
    return groups


def advance_policy(split,count,arms=None):
    from scripts.v4_trials import run_stage
    from scripts.v4_score import advance
    groups=ensure_worlds(split,count)
    frozen=seal_test_worlds(groups) if split=="test" else None
    if split=="test" and not (WORK/split/"evaluation/catalog.json").is_file():
        scoring=advance(split)
        if not (WORK/split/"evaluation/catalog.json").is_file():
            return {"groups":len(groups),"trials":{"status":"independent_inventory_pending","pending":[]},"evaluation":scoring}
    trial=run_stage(split,groups=groups,arms=arms,freeze=frozen)
    scoring=advance(split)
    return {"groups":len(groups),"trials":trial,"evaluation":scoring}


def compact_result(result):
    return {k:v for k,v in result.items() if k not in ("cases","answers","traces","claims","reports","metric_rows","macro")}


def lifecycle(phase="all",offline=False,resume=True):
    """Run every reachable stage and stop only at a real outstanding dependency."""
    WORK.mkdir(parents=True,exist_ok=True)
    with (WORK/"queue.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return _lifecycle(phase,offline)


def _lifecycle(phase,offline):
    from scripts.v4_score import summary_current
    blocks=dev_design()
    stages={};ready=[];state={"study":STUDY,"formal_test_runs":0,"project_complete":False,"h":real_branch()}
    if phase=="test" and not LOCK.exists():
        return 3,dict(state,status="FORMAL_NOT_FROZEN",next="Advance the development queue to the independently reviewed freeze.")
    def record(split,count,arms=None):
        outcome=advance_policy(split,count,arms)
        stages[split]={"groups":outcome["groups"]}
        for field in ("trials","evaluation"):
            result=outcome[field]
            stages[split][field]=compact_result(result)
            for job in result.get("pending",[]):
                ready.append(dict(job,split=split,stage=field))
        return outcome
    if phase!="test":
        for block in blocks:
            record(block["split"],block["count"],block.get("method_arms"))
    state.update(stages=stages,ready=ready,offline=offline,formal_frozen=LOCK.is_file(),external_transport="included native subscription")
    scored=all((WORK/b["split"]/"evaluation/summary.json").is_file() and
               summary_current(b["split"]) for b in blocks)
    if not scored:
        status="DEVELOPMENT_WORK_READY" if ready else "DEVELOPMENT_INPUT_REQUIRED"
        action="Process the listed visible packets on the included subscription and resume; export immutable outputs before advancing."
        code=75
    else:
        last=blocks[-1]["split"]
        owner_review=load(WORK/last/"evaluation/summary.json")
        write_table(PAPER/"development_group_metrics.csv",group_rows(owner_review))
        if LOCK.exists():
            frozen=validate_lock();reasons=[]
        else:
            frozen,reasons=decision_evidence(blocks)
        state["freeze_unmet"]=reasons
        if reasons:
            status="DEVELOPMENT_DECISION_REQUIRED";action="Evaluate the complete reports and register the next independent cohort or the justified freeze decision."
            code=75
        else:
            if not LOCK.exists():
                if any((WORK/"test"/folder).is_dir() and any((WORK/"test"/folder).iterdir()) for folder in ("public","gold")):
                    raise ValueError("independent worlds already exist before freeze")
                save(LOCK,frozen)
            state["formal_frozen"]=True
            if phase=="develop":
                status="DEVELOPMENT_COMPLETE_TEST_READY";action="Run the all or test phase under the frozen sample and cost plan."
                code=0
            else:
                result=record("test",frozen["size"]["n"],frozen["method_arms"])
                score=WORK/"test/evaluation/summary.json"
                state["formal_test_runs"]=int(result["trials"].get("status")=="complete")
                probes_pending=[]
                if (WORK/"test/evaluation/catalog.json").is_file():
                    from scripts.v4_supplements import fixed
                    fixed("test")
                    for role in ("direct","ledger","reference"):
                        prompt=WORK/"test/mechanisms"/f"{role}-0.json"
                        reply=prompt.with_suffix(".out.json")
                        if not reply.is_file():
                            probes_pending.append(dict(split="test",stage="fixed_event_questions",input=relative(prompt),output=relative(reply)))
                    ready.extend(probes_pending)
                if not score.is_file() or not summary_current("test") or probes_pending:
                    status="FROZEN_TEST_WORK_READY";action="Finish only the frozen independent packets and both blind scoring passes."
                    code=75
                else:
                    results=load(score);write_table(PAPER/"test_group_metrics.csv",group_rows(results))
                    from scripts.paper_v4_results import export
                    from scripts.paper_v4_audits import catalog
                    from scripts.paper_v4_navigation import curves
                    from scripts.paper_v4_cases import materials,examples,sensitivity
                    from scripts.paper_adjudication import export as adjudication
                    for subset in [b["split"] for b in blocks]+["test"]:
                        export(subset)
                        catalog(subset)
                        curves(subset)
                        examples(subset,materials(subset))
                        adjudication(subset)
                    sensitivity()
                    status="SYNTHETIC_STUDY_SCORED";action=state["h"]["next"]
                    code=0
    state.update(status=status,next_action=action)
    # Ready packets can include the full path; they remain private.
    save(WORK/"queue.json",state)
    public={"study":STUDY,"status":status,"next_action":action,"formal_frozen":state["formal_frozen"],
            "formal_test_runs":state["formal_test_runs"],"h_status":state["h"]["status"],"project_complete":False,
            "native_tasks_ready":len(ready),"cohorts":{s:x["groups"] for s,x in stages.items()},
            "resume":"python scripts/run_pipeline.py --phase all --resume"}
    save(PAPER/"lifecycle.json",public)
    if "stages" in state:
        # No historical G4 or G5 status is changed by this full-report protocol.
        prior=load(ART/"status.json")
        prior.update(overall=status,core_complete=False,checkpoint="paper/v4/lifecycle.json",resume=public["resume"],
                     next_action=action,current_study=STUDY)
        save(ART/"status.json",prior)
    return code,state
