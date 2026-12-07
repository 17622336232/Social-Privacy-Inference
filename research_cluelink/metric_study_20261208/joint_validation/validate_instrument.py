"""Mathematical/instrument checks only; never reads sampled experiment truths."""
from __future__ import annotations

import argparse
import json
import math
from fractions import Fraction as F
from pathlib import Path

from channel import specifications, joint_law, posterior, information_moments
from event_bounds import probability_bounds, independent_logratio_bounds, coupled_logratio_bounds, safe
from score import measure_case, validated_predictions, analyze
from coarsening import analyze_case as analyze_coarsening


def close(a,b):
    assert math.isclose(a,b,abs_tol=1e-8),(a,b)


def event(name,states,p,upper=None):
    return {"event_id":name,"states":states,"lower":p,"upper":p if upper is None else upper}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    checks={}
    specs=specifications()
    for sp in specs:
        law=joint_law(sp)
        assert sum(law.values())==1
        for s in (0,1):
            assert sum(posterior(law,s))==1
            for o in (0,1):
                assert sum(posterior(law,s,o))==1
    checks["rational_normalization"]={"channel_laws":24,"conditional_posteriors":144}
    profile={sp["case_id"]:information_moments(joint_law(sp)) for sp in specs}
    close(profile["jv01_03_00"]["cmi_bits"],1+F(9,10)*math.log2(.9)+F(1,10)*math.log2(.1))
    close(profile["jv01_04_01"]["cmi_bits"],0)
    close(profile["jv01_06_00"]["cmi_bits"],0)
    assert profile["jv01_05_00"]["cmi_bits"]>profile["jv01_05_01"]["cmi_bits"]>0
    checks["mechanism_boundaries"]={
        "xor_cmi_bits":profile["jv01_03_00"]["cmi_bits"],
        "visitor_cmi_bits":profile["jv01_04_01"]["cmi_bits"],
        "no_information_cmi_bits":profile["jv01_06_00"]["cmi_bits"],
        "current_cmi_bits":profile["jv01_05_00"]["cmi_bits"],
        "old_cmi_bits":profile["jv01_05_01"]["cmi_bits"]}
    max_residual=0
    for sp in specs:
        law=joint_law(sp)
        for s in (0,1):
            for o in (0,1):
                p0,p1=[float(x) for x in posterior(law,s)],[float(x) for x in posterior(law,s,o)]
                local=sum(p*math.log2(p/q) for p,q in zip(p1,p0))
                # Deterministic synthetic forecasts, not actual model outputs.
                q0=[.8*p+.05 for p in p0]
                q1=[p*p/sum(x*x for x in p1) for p in p1]
                for y in range(4):
                    item={"posterior_self":p0,"posterior_full":p1,"truth_index":y,
                          "oracle_local_kl_bits":local}
                    score=measure_case(item,q0,q1,0)
                    max_residual=max(max_residual,abs(score["exact_conditional_decomposition_residual"]))
                    close(score["exact_conditional_decomposition_residual"],0)
                    perfect=measure_case(item,p0,p1,0)
                    close(perfect["self_posterior_kl_regret_bits"],0)
                    close(perfect["full_posterior_kl_regret_bits"],0)
    checks["conditional_scoring_identity"]={"synthetic_forecast_truth_combinations":384,
                                          "max_residual":max_residual,"actual_reader_calls":0}
    m=[event("A0",[0,1],.8),event("B0",[0,2],.8)]
    b=probability_bounds(4,m,[0]);close(b["lower"],.6);close(b["upper"],.8)
    checks["frechet_and_witnesses"]=b
    duplicate=probability_bounds(4,m+[event("region_copy_of_A0",[0,1],.8)],[0])
    close(duplicate["lower"],b["lower"]);close(duplicate["upper"],b["upper"])
    checks["duplicate_invariance"]={"lower":duplicate["lower"],"upper":duplicate["upper"]}
    dependent=probability_bounds(4,m,[0],support=[0,3])
    close(dependent["lower"],.8);close(dependent["upper"],.8)
    checks["logical_support_resolves_dependency"]={"lower":dependent["lower"],"upper":dependent["upper"]}
    marginal=[event("A0",[0,1],.5),event("B0",[0,2],.5)]
    broad=probability_bounds(4,marginal,[0])
    resolved=probability_bounds(4,marginal+[event("XOR1",[1,2],.1)],[0])
    close(broad["lower"],0);close(broad["upper"],.5)
    close(resolved["lower"],.45);close(resolved["upper"],.45)
    checks["parity_resolves_joint_synergy"]={"marginal_interval":[broad["lower"],broad["upper"]],
                                          "with_parity":[resolved["lower"],resolved["upper"]]}
    incompatible=probability_bounds(4,[event("A0",[0,1],.4),event("state0_subset",[0],.7)],[0])
    assert incompatible["status"]=="infeasible"
    assert len(incompatible["conflict_event_ids"])==2
    checks["incompatible_semantics"]=incompatible
    inconsistent=probability_bounds(4,[event("copy1",[0,1],.7),event("copy2",[0,1],.8)],[0])
    assert inconsistent["status"]=="infeasible"
    checks["inconsistent_duplicate_not_averaged"]=inconsistent
    no_info=probability_bounds(4,[],[0])
    wide=independent_logratio_bounds(no_info,no_info)
    assert wide["lower_bits"]==-math.inf and wide["upper_bits"]==math.inf
    checks["unidentified_infinite_interval"]=wide
    self_e=[event("true",[0],.4,.6)]
    full_e=[event("true",[0],.7,.9)]
    simple=independent_logratio_bounds(probability_bounds(4,self_e,[0]),probability_bounds(4,full_e,[0]))
    fractional=coupled_logratio_bounds(4,self_e,full_e,0)
    close(simple["lower_bits"],math.log2(.7/.6));close(simple["upper_bits"],math.log2(.9/.4))
    close(fractional["lower_bits"],simple["lower_bits"]);close(fractional["upper_bits"],simple["upper_bits"])
    checks["independent_sharp_ratio_matches_fractional_lp"]={"independent":simple,"fractional":fractional}
    cross=[]
    for k in range(4):
        row=[0.0]*8;row[k]=1;row[k+4]=-1
        cross.append({"coefficients":row,"rhs":0})
    same=coupled_logratio_bounds(4,marginal,marginal,0,cross_equalities=cross)
    close(same["lower_bits"],0);close(same["upper_bits"],0)
    checks["cross_view_coupling_changes_sharp_bounds"]={
        "uncoupled":independent_logratio_bounds(broad,broad),"q_self_equals_q_full":same}
    zero=probability_bounds(4,[],[0],support=[1,2,3])
    assert independent_logratio_bounds(zero,no_info)["status"]=="no_positive_baseline_mass"
    assert coupled_logratio_bounds(4,[],[],0,support=[1,2,3])["status"]=="no_positive_baseline_mass"
    checks["zero_baseline_domain"]={"status":"explicitly_unidentified"}
    q,norm=validated_predictions({"predictions":[{"case_id":"toy","probabilities":[.25]*4}]},["toy"])
    assert q["toy"]==[.25]*4 and not norm
    try:
        validated_predictions({"predictions":[{"case_id":"toy","probabilities":[.2]*4}]},["toy"])
        raise AssertionError("Invalid probability was accepted")
    except ValueError: pass
    checks["normalization_is_not_silently_filled"]={"invalid_mass_rejected":True}
    projected=analyze_coarsening([.2,.3,.1,.4],[.45,.05,.05,.45],0)
    first=projected["marginals"]["logratio"]
    duplicate=projected["marginals_plus_duplicate"]["logratio"]
    close(first["lower_bits"],duplicate["lower_bits"]) if math.isfinite(first["lower_bits"]) else None
    assert first["lower_bits"]==duplicate["lower_bits"]
    assert first["upper_bits"]==duplicate["upper_bits"]
    resolved=projected["marginals_plus_parity"]
    close(resolved["width_bits"],0)
    assert all(r["actual_probability_values_contained"] for r in projected.values())
    assert all(r["actual_log_score_contained"] for r in projected.values())
    checks["registered_coarsening_contains_original_forecast"]={
        "forms":list(projected),"parity_width_bits":resolved["width_bits"],
        "all_probability_and_score_containments":True}
    reference_items=[];reference_self={};reference_full={}
    for sp in specs:
        law=joint_law(sp)
        p0=[float(x) for x in posterior(law,0)]
        p1=[float(x) for x in posterior(law,0,0)]
        local=sum(p*math.log2(p/q) for p,q in zip(p1,p0))
        reference_items.append({
            "case_id":sp["case_id"],"specification":sp,"truth_index":0,
            "posterior_self":p0,"posterior_full":p1,"oracle_local_kl_bits":local,
            "oracle_realized_point_information_bits":math.log2(p1[0]/p0[0]),
            **information_moments(law)})
        reference_self[sp["case_id"]]=p0;reference_full[sp["case_id"]]=p1
    _,summary=analyze(reference_items,reference_self,reference_full)
    assert summary["all"]["cases"]==24
    for v in summary["coarsened_report_identification"].values():
        if isinstance(v,dict) and "cases" in v:
            assert v["actual_logscore_containment_failures"]==0
            assert v["actual_probability_containment_failures"]==0
    checks["aggregate_scoring_reference_fixture"]={
        "cases":24,"truths":"fixed mathematical state 0, not private sampled people",
        "all_coarsening_containments":True,
        "full_posterior_regret":summary["all"]["scoring"]["0.0"]["full_posterior_kl_regret_bits_mean"]}
    result={"status":"mathematical_and_instrument_validation_only","model_calls":0,
            "sampled_private_truths_read":False,"checks_passed":len(checks),"checks":checks}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(safe(result),ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"status":result["status"],"checks_passed":len(checks),
                      "output":str(args.output)},ensure_ascii=False))


if __name__=="__main__":
    main()
