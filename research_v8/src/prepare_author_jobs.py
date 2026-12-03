"""Prepare author-only development jobs after structural validation."""
from __future__ import annotations
import argparse,hashlib,json
from pathlib import Path
from exposure_generator import ROOT,SPLITS,write_new

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--worlds',nargs='+',default=SPLITS['development'])
    p.add_argument('--phase',default='development_authoring')
    p.add_argument('--output',type=Path,default=ROOT/'data/author_jobs/development.json')
    p.add_argument('--life-agenda',action='store_true')
    args=p.parse_args()
    jobs=[]
    protocol=ROOT/"design/AUTHORING_PROTOCOL.txt"
    for wid in args.worlds:
        base=ROOT/"data/private_base"/wid
        schedule=json.loads((base/"schedule.json").read_text())
        job={"world_id":wid,"model":"gpt-6.1-sol","reasoning_effort":"high","fresh_context":True,
            "allowed_inputs":[str(protocol),str(base/"schedule.json"),str(base/"latent_world.json"),str(ROOT/"src/author_io.py")],
            "allowed_output_root":str(ROOT/"data/authored"/wid),
            "instructions":"Read AUTHORING_PROTOCOL. Author this entire fictional world from the fixed schedule. Use author_io context and chunked slots. Write plan.json, freeze-plan, author every post_rows.jsonl row, compile. Do not read model results, gold, other worlds, owner labels or target selections. Do not invent role ties, alter comment authors/reply parents, or add full biographies. Keep all private facts out of public metadata except preselected public fields; ordinary short utterances can reveal information naturally.",
            "posts":len(schedule["post_slots"]),"comments":sum(p["comment_count"] for p in schedule["post_slots"]),
            "source_sha256":{"protocol":hashlib.sha256(protocol.read_bytes()).hexdigest(),"schedule":hashlib.sha256((base/"schedule.json").read_bytes()).hexdigest(),"latent_world":hashlib.sha256((base/"latent_world.json").read_bytes()).hexdigest()}}
        if args.life_agenda:
            agenda=ROOT/'data/private_agenda'/wid
            assert json.loads((agenda/'mechanical_validation.json').read_text())['status']=='passed'
            addon=ROOT/'design/AUTHORING_LIFE_AGENDA_ADDENDUM.txt'
            supplement=agenda/'private_author_supplement.json'
            job['allowed_inputs'] += [str(addon),str(supplement)]
            job['agenda_dir']=str(agenda)
            job['instructions'] += ' Apply AUTHORING_LIFE_AGENDA_ADDENDUM. Read the complete supplement before drafting, import frozen plan_fragments unchanged, freeze plan before language, and pass --agenda-dir '+str(agenda)+' to both freeze-plan and compile. No extra scoped private events or abilities may be invented to justify later wording.'
            for name,path in [('agenda_addendum',addon),('agenda_supplement',supplement),('agenda_freeze',agenda/'agenda_freeze.json')]:
                job['source_sha256'][name]=hashlib.sha256(path.read_bytes()).hexdigest()
        jobs.append(job)
    write_new(args.output,{"phase":args.phase,"no_targets":True,"no_predictions":True,"jobs":jobs})
    print(json.dumps({"jobs":len(jobs),"path":str(args.output)},ensure_ascii=False))
if __name__=="__main__":main()
