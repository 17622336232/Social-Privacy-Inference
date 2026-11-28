"""Private dataset, paper and checksum-verified versioned reproduction archives."""
import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.package_v4_study import (ART,SYNTHETIC_LOCAL,HISTORICAL_DATA,git,safe_relative,file_tree,members,git_checkpoint,archive,sha)
from src.study_io import load,put

def release(dst):
    dst=Path(dst).resolve();dst.mkdir(parents=True,exist_ok=True)
    base=ART/'local/v5';paper=ART/'paper/v5';reg=ART/'gates/versions/v5'
    checkpoint=git('rev-parse','HEAD').decode().strip()
    tracked={ROOT/s for s in git('ls-files','-z').decode().split('\0') if s}
    tracked={p for p in tracked if p.is_file() and not p.is_symlink() and safe_relative(p.relative_to(ROOT))}
    native=file_tree(base)
    for n in SYNTHETIC_LOCAL:native.update(file_tree(ART/'local'/n))
    for n in HISTORICAL_DATA:native.update(file_tree(ART/n))
    data=set()
    for d in sorted(base.iterdir()):
        if d.is_dir() and (d/'public').is_dir():
            for n in ('public','gold','evaluation','fixed_events'):
                data.update(file_tree(d/n))
            data.update(p for p in d.glob('*.json') if p.is_file())
    from scripts.v5_dataset_report import build as data_report
    data.add(data_report())
    data.update(paper.glob('corpus_*.csv'));data.add(paper/'corpus_independence.json')
    for name in ('data_quality.json','program_opportunities.json','audited_sources.csv','audited_oracle.csv','inventory_interreader.csv','inventory_interreader_by_group.csv','immediate_scope_sensitivity.csv','paired_source_increments.csv'):
        data.update(paper.glob('*/'+name))
    products=[]
    state=load(paper/'lifecycle.json');metadata=dict(checkpoint=checkpoint,state=state,study='V5',mode='private synthetic delivery')
    common={'RELEASE.json':json.dumps(metadata,ensure_ascii=False,indent=2)+'\n'}
    guide=f"""# 社交媒体跨账号普通事实评测

检出版本为 {checkpoint}。在解压目录的 research-work 中执行：

```bash
python scripts/run_pipeline.py --phase all --resume --offline
```

入口依据原始回执和预先冻结的规则推进研究。原生订阅评测的独立任务和下一步在 artifacts/local/v5/queue.json，方法预测由 scripts/v5_actor.py 提交。没有模型后端时已封存工作可以离线重现，新任务需要同模型同强度的隔离订阅上下文。旧 V4 使用 --study v4。研究数据、构造参考、盲核、访问路径、训练输入与权重、逐条模型回执及时间口径均可查。批评分的单位与后端调用或延迟分别记录。Git bundle 仅含本地提交历史，可单独 git clone -b main Social-Privacy-Inference.bundle。全部测试参考仅供此私有复现包内审阅。
"""
    with tempfile.TemporaryDirectory(dir=dst) as tmp:
        work=Path(tmp);bundle=git_checkpoint(work)
        for tag,items in [('Dataset',data|file_tree(reg)),('Paper',file_tree(paper)|file_tree(reg)),('Reproduction',tracked|native|file_tree(paper)|file_tree(reg))]:
            files=members(items,'research-work')
            if tag=='Reproduction':files['Social-Privacy-Inference.bundle']=bundle
            f=work/('Social_Privacy_V5_'+tag+'.zip');archive(f,files,{**common,'START_HERE.md':guide})
            os.replace(f,dst/f.name);products.append(dst/f.name)
    stages=[s for s in ('test2','test','dev2','dev') if (paper/s/'manuscript/manuscript_zh.pdf').exists()]
    if stages:
        stage=stages[0]
        for lang in ('zh','en'):
            p=paper/stage/'manuscript'/('manuscript_'+lang+'.pdf')
            if p.exists():shutil.copy2(p,dst/('Social_Privacy_V5_'+stage+'_Manuscript_'+lang.upper()+'.pdf'))
    put(dst/'SHA256.txt',''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in products))
    return [str(p) for p in products]
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('destination',type=Path)
    print(json.dumps(release(p.parse_args().destination),ensure_ascii=False))
