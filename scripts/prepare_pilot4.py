"""Render the first four development groups with frozen authored disclosures, and audit the actual text."""
import json
import re
import sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import digest,load,save,lines,rows
from src.scenarios import design
from src.snapshot_builder import build
from src.evidence import Evidence
from src.validation import check_group,indistinguishable
from scripts.reader_cases import prepare as make_packets
ART=ROOT/"artifacts"


def prepare():
    render=load(ROOT/"data/pilot4/disclosures.json")
    seed=load(ART/"gates/development_protocol.json")["seed"]
    base=ART/"generated"/("pilot4-"+digest(render)[:16])
    records=[]; audits=[]; qa=[]
    for i in range(4):
        spec=design("pilot",i,seed)
        g=spec["group"]
        text=render[g]
        for k,disc in spec["disclosures"].items():
            original=disc["text"]
            required=set(re.findall(r"@[^\s，。！]+|「[^」]+」|\d+月\d+日",original))
            missing=[s for s in required if s not in text[k]]
            if missing:raise ValueError((g,k,missing))
        row=build(base,"pilot",i,seed,text)
        folder=base/"pilot"/g
        checks=check_group(folder)
        if checks["failed"]:raise ValueError((g,checks["failed"]))
        if i==3:
            pair=indistinguishable(folder)
            if not (pair["public_bytes_identical"] and pair["role_flipped"] and pair["supported_predictions_identical"]):
                raise ValueError("ambiguous pair changed")
        ev=Evidence(folder)
        audits.append(ev.audit("pilot",g))
        qa.append({"group":g,"passed_structure_checks":checks["checks"],"allowed_mentions_dates_codes_preserved":True,
                   "semantic_validity":"requires independent review","manual_human_review":False})
        records.append(row)
    q,gold=make_packets(records,base,"pilot4_probe")
    save(ART/"pilot/pilot4_manifest.json",{"base":str(base.relative_to(ROOT)),"groups":records,"qa":qa,"status":"authored development draft; no independent validity claim",
        "source":"data/pilot4/disclosures.json","rendered_disclosures":sum(len(x) for x in render.values()),"input_hash":digest(render),
        "public_probe_count":len(q),"probe_roles":dict(Counter(r["expected"] for r in gold))})
    lines(ART/"gates/pilot4_opportunity_audit.jsonl",audits)
    return records

if __name__=="__main__":print("built",len(prepare()),"draft pilot groups")
