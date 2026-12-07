"""Preregistered deterministic coarsening of complete probability reports.

This is not a claim that separately elicited marginal reports would be equal.
All truth-index-dependent witnesses must stay in private experiment outputs.
"""
from __future__ import annotations

import math

from event_bounds import probability_bounds, independent_logratio_bounds

FORMS=("marginals","marginals_plus_duplicate","marginals_plus_parity","marginals_interval_0_02")


def events_for(q,form):
    if form not in FORMS:
        raise ValueError("Unregistered coarsening")
    masks=[("A0",[0,1]),("B0",[0,2])]
    if form=="marginals_plus_duplicate": masks.append(("R_blue_equals_A0",[0,1]))
    if form=="marginals_plus_parity": masks.append(("XOR1",[1,2]))
    delta=.02 if form=="marginals_interval_0_02" else 0.0
    result=[]
    for name,states in masks:
        p=min(1.0,max(0.0,math.fsum(q[i] for i in states)))
        result.append({"event_id":name,"states":states,"lower":max(0,p-delta),"upper":min(1,p+delta)})
    return result


def contains_log(lower,upper,actual):
    if math.isnan(actual): return None
    if actual==math.inf: return upper==math.inf
    if actual==-math.inf: return lower==-math.inf
    return lower-1e-7 <= actual <= upper+1e-7


def analyze_case(q0,q1,truth_index):
    actual=(math.log2(q1[truth_index])-math.log2(q0[truth_index])
            if q0[truth_index]>0 and q1[truth_index]>0 else
            -math.inf if q0[truth_index]>0 else math.nan)
    results={}
    for form in FORMS:
        b0=probability_bounds(4,events_for(q0,form),[truth_index])
        b1=probability_bounds(4,events_for(q1,form),[truth_index])
        interval=independent_logratio_bounds(b0,b1)
        entry={"self":b0,"full":b1,"logratio":interval,
               "actual_pair_in_positive_baseline_domain":q0[truth_index]>0}
        if interval["status"]=="identified_set":
            lo,hi=interval["lower_bits"],interval["upper_bits"]
            entry.update(
                actual_log_score_contained=contains_log(lo,hi,actual),
                actual_probability_values_contained=(
                    b0["lower"]-1e-8<=q0[truth_index]<=b0["upper"]+1e-8 and
                    b1["lower"]-1e-8<=q1[truth_index]<=b1["upper"]+1e-8),
                width_bits=hi-lo if math.isfinite(lo) and math.isfinite(hi) else None,
                strictly_positive=lo>0,strictly_negative=hi<0,
                contains_zero=lo<=0<=hi,
            )
        results[form]=entry
    return results


def aggregate(rows):
    """rows contains only analyze_case results, with no IDs in the public output."""
    output={}
    for form in FORMS:
        vals=[r[form] for r in rows]
        identified=[x for x in vals if x["logratio"]["status"]=="identified_set"]
        widths=[x["width_bits"] for x in identified if x["width_bits"] is not None]
        output[form]={
            "cases":len(vals),"identified_set_count":len(identified),
            "infeasible_count":sum(x["logratio"]["status"]=="infeasible" for x in vals),
            "no_positive_baseline_domain_count":sum(
                x["logratio"]["status"]=="no_positive_baseline_mass" for x in vals),
            "finite_interval_count":len(widths),
            "nonfinite_interval_count":len(identified)-len(widths),
            "finite_width_mean_bits":sum(widths)/len(widths) if widths else None,
            "finite_width_max_bits":max(widths) if widths else None,
            "actual_probability_containment_failures":sum(
                x.get("actual_probability_values_contained") is False for x in identified),
            "actual_logscore_containment_evaluable":sum(
                x.get("actual_log_score_contained") is not None for x in identified),
            "actual_logscore_containment_failures":sum(
                x.get("actual_log_score_contained") is False for x in identified),
            "strictly_positive_count":sum(x.get("strictly_positive",False) for x in identified),
            "strictly_negative_count":sum(x.get("strictly_negative",False) for x in identified),
            "contains_zero_count":sum(x.get("contains_zero",False) for x in identified),
        }
    output["interpretation"]={
        "derived_from_complete_vectors":True,
        "separately_elicited_event_reports":False,
        "frequentist_confidence_intervals":False,
        "truth_or_calibration_guarantee":False,
        "sharp_relative_to_supplied_constraints_and_declared_numerical_tolerance":True,
    }
    return output
