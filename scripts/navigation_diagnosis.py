"""Fresh budget-16 head-to-head, with an independently blind common endpoint reader."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,save,digest
from src.study_tasks import register,FORMAT,RUN
from src.visible_study import Visible
from scripts.paired_diagnosis import WORK
BASE='你的目标是在 16 页预算中，获得尽可能多的、能够由独立来源原文支持、超出目标全部自写内容的真实信息。可自由查看目前已见入口，也可检查日期、身份、反证及评论。每次 visit 输入 {"page":"合法入口ID","why":"简短选择理由"}。预算用完后返回 {"done":true}。独立读者会阅读你实际取得的材料。'
def prepare():
    m=load(ROOT/'artifacts/pilot/pilot4_revised.json'); regs={}
    for g in m['groups']:
        path=ROOT/m['base']/g['split']/g['group']/'snapshot'
        for mode,display in [('general','入口按网页先后排列，自主选择。'),('priority','入口按已读原文估计收益排列，自主选择。')]:
            regs.setdefault(mode,{})[g['group']]=register('d2-nav-'+mode+'-'+g['group'],'navigation',BASE+display,snapshot=path,budget=16)
    save(WORK/'nav_tickets.json',regs)
    return regs
def readers():
    m=load(ROOT/'artifacts/pilot/pilot4_revised.json');tks=load(WORK/'nav_tickets.json');out={}
    for mode,groupmap in tks.items():
        for group,t in groupmap.items():
            if not (RUN/t/'raw.txt').is_file():continue
            g=next(x for x in m['groups'] if x['group']==group);v=Visible(ROOT/m['base']/g['split']/group/'snapshot')
            path=load(RUN/t/'state.json')['visited'];obs={'target':{'id':v.target,'name':v.people[v.target]},'pages':[v.page(v.pages[k]) for k in path]}
            out.setdefault(mode,{})[group]=register('d2-endread-'+digest(obs)[:18],'static',FORMAT,obs)
    save(WORK/'nav_readers.json',out)
    return out
if __name__=='__main__':print(readers() if '--readers' in sys.argv else prepare())
