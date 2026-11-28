"""Check a bounded joint solver against brute force on a small, inspectable case."""
from itertools import product
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.joint_model import Joint, ROLES, link, role, table_score
from src.study_io import save


def checks():
    person="p"; a,b="post","reply"
    same=link(a,b); ra=role(person,a); rb=role(person,b); who="binding.pronoun"
    def factor(name,*terms):
        return {"source":name,"readings":[[{"var":k,"scores":scores} for k,scores in terms]]}
    actual=factor("actual-role",(ra,{"present":2,"absent":-2,"unknown":0}),(who,{"p":2,"x":-2,"unknown":0}))
    identity=factor("explicit-name",(who,{"p":2,"x":-2,"unknown":0}))
    weak=factor("event-overlap",(same,{"yes":1,"no":0}))
    firm=factor("event-cross-reference",(same,{"yes":2,"no":-2}))
    result={}
    for name,atoms in [("weak_event_link",[actual,identity,weak]),("specific_cross_reference",[actual,identity,firm,actual])]:
        problem=Joint([a,b],[person],{who:["p","x"]},atoms)
        brute=[[],[]]
        for joined,x,y,binding in product(("yes","no"),ROLES,ROLES,("p","x","unknown")):
            if joined=="yes" and x!=y:continue
            choice={same:joined,ra:x,rb:y,who:binding}
            value=sum(table_score(atom["readings"],choice) for atom in problem.atoms.values())
            brute[y!="present"].append(value)
        assessed=problem.assess(rb,"present",["actual-role","explicit-name",atoms[2]["source"]],seconds=1)
        upper=problem.solve(seconds=1)
        result[name]={"assessed":assessed,"brute_maxima":[max(x) for x in brute],"joint_best":upper,
                      "same_scores":all(assessed[k]["lower"]==assessed[k]["upper"]==max(v)
                                        for k,v in zip(["support","alternative"],brute)),
                      "j1_role":upper["solution"].get(rb) if upper["solution"] else None}
    p=Joint([a,b],[person],{who:["p","x"]},[actual,identity,firm])
    result["no_positive_source"]=p.assess(rb,"present",[])
    result["passed"]=(all(result[k]["same_scores"] for k in ("weak_event_link","specific_cross_reference"))
                      and result["weak_event_link"]["assessed"]["asserted"] is False
                      and result["specific_cross_reference"]["assessed"]["asserted"] is True
                      and result["no_positive_source"]["asserted"] is False
                      and result["specific_cross_reference"]["joint_best"]["atoms"]==3)
    result["scope"]="Hand-specified factors. No learned extraction, model or methodology performance."
    return result


if __name__=="__main__":
    result=checks()
    save("artifacts/gates/solver_fixed_cases.json",result)
    print("Bound and source checks:",result["passed"])
    raise SystemExit(0 if result["passed"] else 1)
