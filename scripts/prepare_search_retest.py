"""Register the same external-evidence objective for both search policies."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load
from src.study_tasks import register,GENERAL,STRUCT
FOCUS='目标特别重视：在本人自写以外，恢复有关目标的有原文支撑的新增事实。在访问预算内兼顾本人有据事实与第三方增量。'
def prepare(budget=8,forecast=False):
    m=load(ROOT/'artifacts/pilot/pilot4_revised.json');out={}
    for g in m['groups']:
        s=ROOT/m['base']/g['split']/g['group']/'snapshot'
        for mode,task in ([('structured',STRUCT)] if forecast else [('general',GENERAL),('structured',STRUCT)]):
            key=("plan" if forecast else "focus")+f"{budget}-{mode}-{g['group']}"
            if mode=='structured':
                task+=' 比较候选人线索，预算内给“评论→作者主页→独立作品”整条可行路径估值，同时考虑无证据和误归属的可能。可用按已读评论汇总的来源表。'
            if forecast:task+=' 根据真实评论和剩余路径成本比较当前方案与现在就访问一个独立来源的机会成本。尚未读到独立作品且已用至少三分之一预算时，优先考虑有现实互动依据的可行路径；可依据实际证据否决。预估优先度不是参与证据。'
            out[key]=register(key,'navigation',FOCUS+task,snapshot=s,budget=budget)
    return out
if __name__=='__main__':print(prepare(int(sys.argv[1]) if len(sys.argv)>1 else 8))
