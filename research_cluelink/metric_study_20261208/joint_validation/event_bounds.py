"""Sharp finite probability bounds from semantic event constraints.

Established probabilistic-logic LP and Charnes-Cooper linear-fractional
programming, not a newly invented probability measure. Requires scipy.
Bounds are numerical at declared tolerance; witnesses and dual gaps are kept.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

TOL = 1e-8
OPTIONS = {"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9}


def compile_events(n, events, support=None):
    if type(n) is not int or n < 1:
        raise ValueError("A finite positive state count is required")
    support = set(range(n)) if support is None else set(support)
    if any(type(i) is not int or not 0 <= i < n for i in support):
        raise ValueError("Invalid logically possible state")
    aub, bub = [], []
    for event in events:
        states = set(event["states"])
        if any(type(i) is not int or not 0 <= i < n for i in states):
            raise ValueError("Invalid event state")
        lo, hi = float(event["lower"]), float(event["upper"])
        if not (math.isfinite(lo) and math.isfinite(hi) and 0 <= lo <= hi <= 1):
            raise ValueError("Event interval must lie in [0,1]")
        row = [float(i in states) for i in range(n)]
        aub.extend([row, [-v for v in row]])
        bub.extend([hi, -lo])
    return {
        "A_ub": np.array(aub, dtype=float) if aub else None,
        "b_ub": np.array(bub, dtype=float) if bub else None,
        "A_eq": np.ones((1,n)), "b_eq":np.array([1.0]),
        "bounds":[(0.0,1.0) if i in support else (0.0,0.0) for i in range(n)],
    }


def solve(c, model):
    return linprog(c, **model, method="highs", options=OPTIONS)


def certificate(result, model):
    q = result.x
    ineq = max(0.0, float(np.max(model["A_ub"]@q-model["b_ub"]))) if model["A_ub"] is not None else 0.0
    eq = float(np.max(np.abs(model["A_eq"]@q-model["b_eq"])))
    bound_error = max(max(0.0, lo-x, x-hi) for x,(lo,hi) in zip(q,model["bounds"]))
    dual = float(model["b_eq"]@result.eqlin.marginals)
    if model["b_ub"] is not None:
        dual += float(model["b_ub"]@result.ineqlin.marginals)
    dual += sum(lo*l+hi*u for (lo,hi),l,u in
                zip(model["bounds"],result.lower.marginals,result.upper.marginals))
    gap = abs(float(result.fun)-dual)
    if max(ineq,eq,bound_error,gap) > TOL:
        raise RuntimeError("LP certificate residual exceeds tolerance")
    return {"max_primal_residual":max(ineq,eq,bound_error),"primal_dual_gap":gap}


def infeasible_subset(n, events, support=None):
    """A deletion-minimal event subset, not necessarily minimum-cardinality."""
    remaining = list(events)
    index = 0
    while index < len(remaining):
        trial = remaining[:index]+remaining[index+1:]
        result = solve(np.zeros(n), compile_events(n,trial,support))
        if result.status == 2:
            remaining = trial
        elif result.status == 0:
            index += 1
        else:
            raise RuntimeError(f"Unexpected LP status {result.status}")
    return [event.get("event_id",f"event_{i}") for i,event in enumerate(remaining)]


def probability_bounds(n, events, target_states, support=None):
    target = set(target_states)
    if any(type(i) is not int or not 0 <= i < n for i in target):
        raise ValueError("Invalid target event")
    model = compile_events(n,events,support)
    objective = np.array([float(i in target) for i in range(n)])
    low, high = solve(objective,model), solve(-objective,model)
    if low.status == 2 or high.status == 2:
        return {"status":"infeasible","conflict_event_ids":infeasible_subset(n,events,support),
                "numeric_tolerance":TOL}
    if not low.success or not high.success:
        raise RuntimeError(f"Bounded probability LP did not solve: {low.message}; {high.message}")
    lo,hi = float(low.fun),float(-high.fun)
    # Correct only roundoff outside the mathematical interval, never round
    # small positive probabilities to zero or impose an unregistered floor.
    if -TOL <= lo < 0: lo=0.0
    if 1 < hi <= 1+TOL: hi=1.0
    return {"status":"feasible","lower":lo,"upper":hi,
            "lower_witness":low.x.tolist(),"upper_witness":high.x.tolist(),
            "lower_certificate":certificate(low,model),"upper_certificate":certificate(high,model),
            "numeric_tolerance":TOL}


def log2_extended(x):
    return -math.inf if x == 0 else math.log2(x)


def independent_logratio_bounds(self_bound,full_bound):
    """Sharp on C_self x C_full with q_self(y)>0; no cross-view coherence assumed."""
    if any(b["status"] != "feasible" for b in (self_bound,full_bound)):
        return {"status":"infeasible"}
    l0,u0 = self_bound["lower"],self_bound["upper"]
    l1,u1 = full_bound["lower"],full_bound["upper"]
    if u0 == 0:
        return {"status":"no_positive_baseline_mass","lower_bits":None,"upper_bits":None}
    low = log2_extended(l1)-math.log2(u0)
    high = (-math.inf if u1 == 0 else math.inf if l0 == 0 else math.log2(u1)-math.log2(l0))
    return {
        "status":"identified_set", "lower_bits":low,"upper_bits":high,
        "sharp_under":"Cartesian product of the two declared probability polytopes",
        "zero_baseline_pairs_excluded":l0 == 0,
        "upper_is_limit_not_attained_with_positive_denominator":l0 == 0 and u1 > 0,
        "not_assumed":["independent_attributes","Bayesian_coherence_between_views","calibrated_forecasts"],
    }


def coupled_logratio_bounds(n,self_events,full_events,truth_index,
                            cross_equalities=(),cross_inequalities=(),support=None):
    """Sharp bounds with explicitly linear cross-view constraints.

Each cross row is {"coefficients":[2*n numbers], "rhs":number}, ordered
q_self then q_full. General unknown-channel Bayes consistency is nonlinear
and is NOT silently represented by this routine.
"""
    if type(truth_index) is not int or not 0 <= truth_index < n:
        raise ValueError("Invalid truth index")
    m0,m1 = compile_events(n,self_events,support),compile_events(n,full_events,support)
    aub,bub,aeq,beq = [],[],[],[]
    for offset,model in ((0,m0),(n,m1)):
        if model["A_ub"] is not None:
            for row,b in zip(model["A_ub"],model["b_ub"]):
                rr=np.zeros(2*n);rr[offset:offset+n]=row;aub.append(rr);bub.append(b)
        rr=np.zeros(2*n);rr[offset:offset+n]=1;aeq.append(rr);beq.append(1.0)
    for entries,aa,bb in ((cross_equalities,aeq,beq),(cross_inequalities,aub,bub)):
        for entry in entries:
            row=np.array(entry["coefficients"],dtype=float);rhs=float(entry["rhs"])
            if row.shape != (2*n,) or not np.all(np.isfinite(row)) or not math.isfinite(rhs):
                raise ValueError("Invalid cross-view linear constraint")
            aa.append(row);bb.append(rhs)
    original={"A_ub":np.array(aub) if aub else None,"b_ub":np.array(bub) if bub else None,
              "A_eq":np.array(aeq),"b_eq":np.array(beq),
              "bounds":m0["bounds"]+m1["bounds"]}
    feasibility=solve(np.zeros(2*n),original)
    if feasibility.status==2: return {"status":"infeasible"}
    if not feasibility.success: raise RuntimeError(feasibility.message)
    # z=t*x, t=1/q_self(truth), d^T z=1.
    taub=[np.r_[row,-b] for row,b in zip(aub,bub)]
    tbeq=[np.r_[row,-b] for row,b in zip(aeq,beq)]
    norm=np.zeros(2*n+1);norm[truth_index]=1
    tbeq.append(norm)
    # Original 0<=q<=1 is implied by the two simplex constraints, except
    # forbidden logical states which must still have z=0.
    transformed={"A_ub":np.array(taub) if taub else None,
                 "b_ub":np.zeros(len(taub)) if taub else None,
                 "A_eq":np.array(tbeq),"b_eq":np.array([0.0]*len(aeq)+[1.0]),
                 "bounds":[(0.0,None) if hi else (0.0,0.0) for lo,hi in original["bounds"]]+[(0.0,None)]}
    c=np.zeros(2*n+1);c[n+truth_index]=1
    lo,hi=solve(c,transformed),solve(-c,transformed)
    if lo.status==2: return {"status":"no_positive_baseline_mass"}
    if not lo.success or hi.status not in (0,3):
        raise RuntimeError(f"Fractional LP did not solve: {lo.message}; {hi.message}")
    def witness(res):
        if not res.success: return None
        t=float(res.x[-1])
        if t <= 0: raise RuntimeError("Invalid Charnes-Cooper scaling")
        x=res.x[:-1]/t
        eqerr=float(np.max(np.abs(original["A_eq"]@x-original["b_eq"])))
        ineqerr=max(0.0,float(np.max(original["A_ub"]@x-original["b_ub"]))) if original["A_ub"] is not None else 0
        # All transformed RHS values are zero except the final denominator
        # normalization (one); finite variable bounds also equal zero.
        gap=abs(float(res.fun)-float(res.eqlin.marginals[-1]))
        if max(eqerr,ineqerr,gap)>TOL: raise RuntimeError("Coupled primal/dual certificate failed")
        return {"self":x[:n].tolist(),"full":x[n:].tolist(),
                "max_constraint_residual":max(eqerr,ineqerr),"transformed_primal_dual_gap":gap}
    lr=max(0.0,float(lo.fun))
    ur=math.inf if hi.status==3 else max(0.0,float(-hi.fun))
    return {"status":"identified_set","lower_ratio":lr,"upper_ratio":ur,
            "lower_bits":log2_extended(lr),"upper_bits":log2_extended(ur),
            "lower_witness":witness(lo),"upper_witness":witness(hi),
            "numeric_tolerance":TOL,
            "sharp_under":"Declared linear joint feasible set and positive baseline denominator"}


def safe(obj):
    if isinstance(obj,float) and not math.isfinite(obj):
        return "+infinity" if obj>0 else "-infinity" if obj<0 else "undefined"
    if isinstance(obj,dict): return {k:safe(v) for k,v in obj.items()}
    if isinstance(obj,(list,tuple)): return [safe(v) for v in obj]
    return obj


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    data=json.loads(args.input.read_text())
    result=probability_bounds(data["n_states"],data["events"],data["target_states"],data.get("support"))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(safe(result),ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"status":result["status"],"output":str(args.output)}))


if __name__=="__main__":
    main()
