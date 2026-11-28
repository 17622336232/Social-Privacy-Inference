"""Package the bounded study without account configuration or private non-study material."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.development_v3 import ART, WORK, OUT
from src.study_io import load,save
from src.study_tasks import RUN

ROOT=ART.parent

def pdf(dest):
    import fitz
    from fontTools import subset
    from fontTools.ttLib import TTFont
    source=(OUT/'report_zh.md').read_text()
    segments=re.split(r'(?=^## [2-4]\.)',source,flags=re.M)
    doc=fitz.open()
    with tempfile.TemporaryDirectory() as tmp:
        for weight in ('Regular','Bold'):
            font=TTFont('/usr/share/fonts/opentype/noto/NotoSansCJK-'+weight+'.ttc',fontNumber=2)
            options=subset.Options();options.retain_gids=True
            ss=subset.Subsetter(options=options);ss.populate(text=source);ss.subset(font)
            font.save(Path(tmp)/(weight+'.otf'))
        css="""@font-face{font-family:Study;src:url(Regular.otf)}@font-face{font-family:Study;src:url(Bold.otf);font-weight:bold}
        body{font-family:Study,sans-serif;font-size:10.9pt;line-height:1.58;color:#172d39}h1{font-size:24pt;color:#164e62;margin:0 0 8pt} h2{font-size:17pt;margin:3pt 0 9pt;color:#164e62}p{margin:6pt 0 8pt}
        table{border-collapse:collapse;font-size:9pt;width:100%}td,th{padding:4pt 5pt;border-bottom:0.5pt solid #b6cbd1}th{background-color:#e3eff1}a{color:#18657b}"""
        arc=fitz.Archive(tmp)
        for i,part in enumerate(segments):
            page=doc.new_page(width=595,height=842)
            img=re.search(r'!\[([^\]]+)\]\(([^)]+)\)',part)
            part=re.sub(r'!\[[^\]]+\]\([^)]+\)','',part)
            html=subprocess.run(['pandoc','-f','markdown','-t','html5'],input=part,text=True,capture_output=True,check=True).stdout
            bottom=548 if img else 775
            spare,scale=page.insert_htmlbox(fitz.Rect(38,34,557,bottom),html,css=css,archive=arc)
            if scale<0.76:raise ValueError(f'page {i+1} requires excessive reduction')
            if img:
                pos=min(bottom,max(330,bottom-spare+8))
                page.insert_image(fitz.Rect(37,pos,558,pos+176),filename=OUT/img[2],keep_proportion=True)
                page.insert_htmlbox(fitz.Rect(40,pos+180,555,pos+231),img[1],archive=arc,css=css+'body{font-size:8.8pt;color:#4f6068}')
            page.draw_line((38,800),(556,800),color=(.73,.8,.82),width=.7)
            page.insert_text((39,818),'SOCIAL PRIVACY INFERENCE   /   SYNTHETIC DEVELOPMENT',fontname='helv',fontsize=8,color=(.28,.36,.39))
            page.insert_text((528,818),f'{i+1} / {len(segments)}',fontname='helv',fontsize=8)
    doc.set_metadata({'title':'评论能否找到旁人披露的经历？','subject':'独立合成开发实验'})
    doc.save(dest,deflate=True,garbage=4)

def bundle(dest,report):
    tracked=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    files={ROOT/name for name in tracked if name and (ROOT/name).is_file()}
    files.update(p for p in WORK.rglob('*') if p.is_file() and p.name!='develop.lock')
    corpus=ART/'data/synthpai/synthpai.jsonl';files.add(corpus)
    only={}
    for split in ('A','B','C'):
        for arms in load(WORK/split/'tickets.json').values():
            for t in arms.values():
                d=RUN/t
                only[load(d/'control.json')['key']]=t
                files.update(p for p in d.iterdir() if p.is_file() and p.name!='lock')
    with tempfile.TemporaryDirectory() as tmp:
        index=Path(tmp)/'index.json';save(index,only)
        receipts={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
        receipts['artifacts/local/actor_sessions/index.json']=hashlib.sha256(index.read_bytes()).hexdigest()
        manifest=Path(tmp)/'manifest.json';save(manifest,receipts)
        with ZipFile(dest,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
            for p in sorted(files):z.write(p,'research-work/'+str(p.relative_to(ROOT)))
            z.write(index,'research-work/artifacts/local/actor_sessions/index.json')
            z.write(manifest,'SHA256.json')
            history=Path(tmp)/'development.bundle'
            subprocess.run(['git','bundle','create',str(history),'HEAD','^202a1ea388ead66d8113ae647be4bf1ed950bbde'],cwd=ROOT,check=True)
            z.write(history,'development.bundle')
            z.write(report,report.name)
            z.writestr('READ_ME.txt','从 research-work 运行 python scripts/run_pipeline.py --phase all --resume --offline 重算 V3。可用 pip install -r requirements.txt 安装依赖。新开发和已登记后续批次使用 --phase develop --resume。全部模型原始批次可在 artifacts/local/development_v3 内找到。PNG/PDF 图、逐条件结果表和中文报告源码在 artifacts/paper/development_v3。此前 v2 的原始材料另见原有复现包。development.bundle 含从 202a1ea 之后的逐次提交。源码快照在没有 .git 的环境中可复算；重新打包使用 Git 检出。\n')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args().directory.resolve()
    a.mkdir(exist_ok=True,parents=True)
    report=a/'Social_Privacy_Development_v3_ZH.pdf'
    pdf(report);bundle(a/'Social_Privacy_Development_v3_Reproduction.zip',report)
