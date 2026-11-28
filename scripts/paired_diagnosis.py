"""Locked developmental comparison of same-event and actual-participation decisions."""
from collections import defaultdict, deque
from itertools import combinations
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.study_io import load, save, rows, digest, opaque
from src.study_tasks import RUN, register

ART = ROOT / "artifacts"
WORK = ART / "local/diagnosis_v2"
REG = ART / "gates/versions/diagnosis_v2/registration.json"
COMMON = """Use only the supplied fictional messages. A pair asks whether both refer to the same concrete occurrence in the world (if a caption is corrected use what the item depicts). Use same/different/unknown/no_event. no_event means at least one passage lacks any particular event, for example a habit, general recommendation or hypothetical. unknown means possible concrete events whose identity cannot be resolved. At each anchor use present/absent/unknown/no_event for the target's actual physical attendance. Absence needs actual negative evidence. A concrete invitation anchors an event but need not establish attendance. If a passage mentions multiple events resolve its main referent, flag genuine ambiguity. Allowed target duties are recorder, photographer, organizer, performer, other, or JSON null. Duty refers only to what target actually did while attending. Use passage IDs as evidence. Cite the smallest sufficient source set. Each array follows query order. Only output JSON."""
FORMAT = """{"pairs":[{"state":"...","evidence":["f..."],"confidence":0..3}],"roles":[{"state":"...","duty":null,"evidence":["f..."],"confidence":0..3}]}"""
PROMPTS = {
    "qa1":COMMON + " You are an independent semantic annotator. For every question read all passages, follow references across authors, judge strictly from this material. " + FORMAT,
    "qa2":COMMON + " You are an independent semantic annotator. For every question read all passages, follow references across authors, judge strictly from this material. " + FORMAT,
    "direct":COMMON + " As a capable direct reader, consider corrections, alternate explanations and all authors before answering. " + FORMAT,
    "source":COMMON + """ Estimate elementary signed evidence without taking a final vote. For every requested pair state whether a passage lacks an event, and group genuinely independent source sets favoring same or different. For each anchor distinguish a non-event, positive presence and explicit absence. Never count a retelling twice. Return {"pairs":[{"no_event":true/false,"observations":[{"state":"same/different","strength":1 or 2,"evidence":["f..."]}]}],"roles":[{"no_event":true/false,"observations":[{"state":"present/absent","strength":1 or 2,"duty":null or vocabulary,"evidence":["f..."]}]}]}. 2 is unambiguous support with any necessary identity/time anchors; 1 is suggestive. Omit evidence-free alternatives. Retracted or wrong-event observations do not vote."""
}
def public_packet(world):
    return {key:world[key] for key in ("id","target","fragments","pairs","anchors")}

def natural_packets():
    source = next(v["download"] for v in load(ROOT/"data_registry.json")["datasets"] if v["id"]=="synthpai")
    path = ART/"data/synthpai"/source["file"]
    if sha256(path.read_bytes()).hexdigest()!=source["sha256"]:
        raise ValueError("natural corpus checksum")
    seed = load(REG)["seed"]
    groups = defaultdict(list)
    for r in rows(path):
        groups[r["thread_id"]].append(r)
    order = lambda x:sha256((seed+x).encode()).hexdigest()
    sample = sorted(groups,key=order)[:4]
    output = []
    for i,thread in enumerate(sample):
        pool={r["id"]:r for r in groups[thread]}
        root, = [r for r in pool.values() if r["parent_id"] not in pool]
        todo=deque([root]); selected=[]
        while todo and len(selected)<6:
            nxt=todo.popleft(); selected.append(nxt)
            children = [r for r in pool.values() if r["parent_id"]==nxt["id"]]
            todo.extend(sorted(children,key=lambda r:order(r["id"])))
        names={r["id"]:f"f{j+1}" for j,r in enumerate(selected)}
        handle=lambda r:"@"+opaque("synthpai-d2-author",r["author"])[:12]
        passages=[dict(id=names[r["id"]],author=handle(r),text=r["text"],parent=names.get(r["parent_id"])) for r in selected]
        pairs=[[a["id"],b["id"]] for a,b in combinations(passages,2) if a["author"]!=b["author"]][:3]
        anchors=[p["id"] for p in passages[:2]]
        output.append(dict(id="N"+str(i),target=handle(root),fragments=passages,pairs=pairs,anchors=anchors))
    save(WORK/"natural_sampling.json",{"thread_count":len(groups),"sample":sample,"sha256":source["sha256"]})
    return output

def prepare():
    cases=[]
    for name in ["M0","M1","M2","M3"]:
        w=load(WORK/"authoring"/(name+".json"))
        fs={p["id"]:p for p in w["fragments"]}
        ids=set(fs)
        assert w["id"]==name and len(fs)==len(w["fragments"]) and len(w["anchors"])==2
        assert len(w["pairs"])==len(w["key"]["pairs"])==3 and len(w["key"]["duties"])==len(w["key"]["roles"])==2
        assert len(w["key"]["evidence"])==5 and all(set(es)<=ids for es in w["key"]["evidence"])
        assert all(a!=b and fs[a]["author"]!=fs[b]["author"] for a,b in w["pairs"])
        assert set(w["anchors"])<=ids and all(p["parent"] is None or p["parent"] in ids for p in fs.values())
        cases.append(public_packet(w))
    cases+=natural_packets()
    tasks={}
    for c in cases:
        save(WORK/"visible"/(c["id"]+".json"),c)
        for method,prompt in PROMPTS.items():
            t=register("d2-"+method+"-"+digest(c)[:15],"static",prompt,c)
            tasks.setdefault(method,{})[c["id"]]=t
    save(WORK/"alignment_tickets.json",tasks)
    return tasks
