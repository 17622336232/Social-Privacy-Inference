"""Measured native transport for two independent retained-prefix reads."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v5_trials import BASE,REG,stamp,MODEL,EFFORT,file_lock,locked
from scripts.v4_trials import validate_reports
from src.study_io import load,save,put
from scripts.v5_prefix import ARMS

def serve(split,arm,batch,op,filename):
    groups=load(BASE/split/'worlds_sealed.json')['indices'][:4][2*batch:2*batch+2]
    if len(groups)!=2 or arm not in ARMS:raise ValueError('unregistered prefix batch')
    root=BASE/(split+'_prefix');job=root/'transport'/arm/f'batch_{batch:03d}'
    docs=[root/'prefix_native'/arm/(g+'.json') for g in groups]
    if not all(p.is_file() for p in docs):return {'status':'awaiting_real_paths'}
    with file_lock(job):
        if (job/'receipt.json').exists():return {'status':'sealed'}
        allpages=[load(p) for p in docs];packet=dict(instructions=allpages[0]['instructions'],groups=[x['groups'][0] for x in allpages])
        locked(job/'request.json',packet)
        if not (job/'session.json').exists():save(job/'session.json',dict(first_read_utc=stamp(),groups=groups,model=MODEL,effort=EFFORT))
        if op=='read':return packet
        text=Path(filename).read_text();answer=json.loads(text);validate_reports(answer,{},None,groups)
        orig=job/'answer.json'
        if orig.exists() and orig.read_text()!=text:raise ValueError('original response differs')
        put(orig,text)
        for v in answer['reports']:
            locked(root/'prefix_native'/arm/(v['group']+'.out.json'),{'reports':[v]})
        meta=dict(model=MODEL,effort=EFFORT,groups=groups,accepted=stamp(),input_bytes=(job/'request.json').stat().st_size,output_bytes=len(text.encode()),
                  input_sha256=hashlib.sha256((job/'request.json').read_bytes()).hexdigest(),output_sha256=hashlib.sha256(text.encode()).hexdigest())
        save(job/'receipt.json',meta);return {'status':'sealed'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split');p.add_argument('arm');p.add_argument('batch',type=int);p.add_argument('op',choices=['read','submit']);p.add_argument('file',nargs='?')
    a=p.parse_args();print(json.dumps(serve(a.split,a.arm,a.batch,a.op,a.file),ensure_ascii=False,separators=(',',':')))
