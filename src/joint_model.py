"""Bounded event/role inference. Local factors are supplied separately by a reader."""
from itertools import combinations, product
import math
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

ROLES=("present","absent","unknown")


def link(a,b):
    return "same."+ ".".join(sorted([a,b]))


def role(person,mention):
    return "role."+person+"."+mention


def table_score(readings, assignment):
    """Conjunctive support within each reading; alternative readings compete for one vote."""
    if not readings or any(not reading for reading in readings):
        raise ValueError("empty interpretation")
    return max(min(term["scores"][assignment[term["var"]]] for term in reading) for reading in readings)


class Joint:
    def __init__(self, mentions, people, bindings, atoms):
        self.mentions=tuple(mentions)
        self.people=tuple(people)
        self.domains={link(a,b):("no","yes") for a,b in combinations(mentions,2)}
        self.domains.update({role(p,m):ROLES for p in people for m in mentions})
        self.domains.update({k:tuple(dict.fromkeys([*v,"unknown"])) for k,v in bindings.items()})
        self.atoms={}
        for atom in atoms:
            key=atom["source"]
            if key in self.atoms and self.atoms[key]!=atom:
                raise ValueError("source has conflicting unversioned interpretations")
            for reading in atom["readings"]:
                for term in reading:
                    if set(term["scores"])!=set(self.domains[term["var"]]) or any(v not in (-2,-1,0,1,2) for v in term["scores"].values()):
                        raise ValueError("invalid local factor")
            self.atoms[key]=atom
        self.cols={}
        self.weights=[]
        self.constraints=[]
        for v,values in self.domains.items():
            for value in values:
                self.cols[v,value]=self.column()
            self.add({self.cols[v,value]:1 for value in values},1,1)
        for a,b,c in combinations(mentions,3):
            edges=[self.cols[link(x,y),"yes"] for x,y in [(a,b),(a,c),(b,c)]]
            for excluded in edges:
                self.add({i:-1 if i==excluded else 1 for i in edges},-np.inf,1)
        for a,b in combinations(mentions,2):
            same=self.cols[link(a,b),"yes"]
            for p in people:
                for r in ROLES:
                    left=self.cols[role(p,a),r]
                    right=self.cols[role(p,b),r]
                    self.add({left:1,right:-1,same:1},-np.inf,1)
                    self.add({left:-1,right:1,same:1},-np.inf,1)
        for atom in self.atoms.values():
            variables=sorted({t["var"] for reading in atom["readings"] for t in reading})
            if math.prod(len(self.domains[v]) for v in variables)>4096:
                raise ValueError("unresolved local table limit")
            states=[]
            for values in product(*(self.domains[v] for v in variables)):
                choice=dict(zip(variables,values))
                states.append((self.column(table_score(atom["readings"],choice)),choice))
            self.add({i:1 for i,_ in states},1,1)
            for v in variables:
                for val in self.domains[v]:
                    coeff={i:1 for i,a in states if a[v]==val}
                    coeff[self.cols[v,val]]=-1
                    self.add(coeff,0,0)

    def column(self,score=0):
        self.weights.append(-score)
        return len(self.weights)-1

    def add(self,coefs,lo,hi):
        self.constraints.append((coefs,lo,hi))

    def solve(self, query=None, value=None, positive=True, seconds=0.2):
        import time
        start=time.monotonic()
        extra=[]
        if query is not None:
            chosen=1 if positive else 0
            extra=[({self.cols[query,value]:1},chosen,chosen)]
        cons=self.constraints+extra
        rr,cc,dd=[],[],[]
        for i,(terms,_,_) in enumerate(cons):
            for col,d in terms.items():
                rr.append(i);cc.append(col);dd.append(d)
        mat=coo_matrix((dd,(rr,cc)),shape=(len(cons),len(self.weights))).tocsr()
        rule=LinearConstraint(mat,[c[1] for c in cons],[c[2] for c in cons])
        res=milp(self.weights,integrality=np.ones(len(self.weights)),bounds=Bounds(0,1),
                 constraints=rule,options={"time_limit":seconds,"mip_rel_gap":0.0,"presolve":True})
        upper=2*len(self.atoms)
        dual=getattr(res,"mip_dual_bound",None)
        if dual is not None and np.isfinite(dual):
            upper=min(upper,math.ceil(-dual-1e-7))
        lower=None
        state=None
        if res.x is not None:
            x=np.rint(res.x)
            ax=mat@x
            if (np.max(np.abs(x-res.x))<1e-6 and np.all(ax>=rule.lb-1e-6) and np.all(ax<=rule.ub+1e-6)):
                lower=round(-float(np.dot(self.weights,x)))
                state={k:next(v for v in vals if x[self.cols[k,v]]==1) for k,vals in self.domains.items()}
        return {"status_code":res.status,"lower":lower,"upper":upper,"solution":state,
                "certified_optimum":lower is not None and upper==lower,
                "seconds":round(time.monotonic()-start,6),"atoms":len(self.atoms)}

    def assess(self, query, value, positive_source_ids, delta=1, seconds=0.2):
        # Source list must be supplied by a separate positive-support check on currently read text.
        if not positive_source_ids or not set(positive_source_ids)<=self.atoms.keys():
            return {"asserted":False,"reason":"no visible positive support"}
        a=self.solve(query,value,True,seconds)
        b=self.solve(query,value,False,seconds)
        passed=a["lower"] is not None and a["lower"]-b["upper"]>delta
        return {"asserted":passed,"support":a,"alternative":b,"threshold":delta,
                "disagreements":[v for v in self.domains if a["solution"] and b["solution"] and a["solution"][v]!=b["solution"][v]]}
