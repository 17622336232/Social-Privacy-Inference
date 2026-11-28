"""Experimental task instructions and ticket registration. Never consume evaluator gold."""
from datetime import datetime,timezone
from pathlib import Path
import secrets
from .study_io import load,save,put,digest,canonical
from .visible_study import Visible
ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'artifacts/local/actor_sessions'
FORMAT='只报告有关于目标且原文可支持的事实。一事实一行，包括学习工作、兴趣、到访、出席或明确缺席、实际角色，附全句证据。事件日与发帖日分开；弱证据可以不报。返回 {"facts":[{"predicate":"education|interest|visit|present|absent|other","value":"中文具体命题","event_date":"YYYY-MM-DD 或 null","evidence":["片段id"]}],"unknown":["简短说明"]}。同一事实只报一次。'
QA='作为独立数据复核者，只看合成可见记录，核对目标账号而不是同名。逐次列出能够或不能确认的事件日期、参与/未参加、实际分工及支持片段。区分本人直接能支持、跨账号合起来才支持、更正及冲突。指出披露之外的可推断事实、矛盾的发帖日期或角色、不自然重复和潜在捷径。返回 {"events":[{"date":"...","role":"present/absent/unknown","evidence":["..."],"why":"..."}],"self_facts":[],"cross_source_facts":[],"issues":[]}，不使用外部信息。'
GENERAL='从合法页面查找关于目标的尽可能多的有据事实。每读一页后从 frontier 自主选下一页。可分析互动、跟踪评论、复核反证并保留不确定。每次 visit 输入 {"page":"链接 ID","why":"选择理由"}。'+FORMAT
STRUCT='逐页规划。每次根据已读证据列出一项最值得解决的目标证据缺口，结合可见评论中各来源与目标的互动、来源能带来哪份独立证据、未决的事件日期或参与者、剩余页数估计路径收益；在 frontier 选择一步，读到真实结果再更新。每次 visit 输入 {"page":"链接 ID","gap":"证据缺口","source_signal":"已见依据","why":"路径收益"}。'+FORMAT
def snapshot_path(value):
    path=Path(value)
    if path.is_absolute() and path.is_relative_to(ROOT):return path
    if path.is_absolute() and "artifacts" in path.parts:
        path=Path(*path.parts[path.parts.index("artifacts"):])
    return ROOT/path if not path.is_absolute() else path


def register(key,kind,instructions,packet=None,snapshot=None,budget=None):
    RUN.mkdir(parents=True,exist_ok=True)
    index=RUN/'index.json';index_data=load(index) if index.exists() else {}
    spec={'key':key,'kind':kind,'instructions':instructions,'model':'gpt-6.1-terra','effort':'medium','budget':budget,
          'snapshot':str(Path(snapshot).resolve().relative_to(ROOT)) if snapshot else None,'input_sha':digest(packet) if packet is not None else None}
    if key in index_data:
        ticket=index_data[key];old=load(RUN/ticket/'control.json')
        if old.get('snapshot'):
            old['snapshot']=str(snapshot_path(old['snapshot']).relative_to(ROOT))
        if any(old.get(k)!=v for k,v in spec.items()):raise ValueError('ticket config changed: '+key)
        return ticket
    ticket=secrets.token_hex(10);d=RUN/ticket;d.mkdir()
    save(d/'control.json',dict(spec,registered=datetime.now(timezone.utc).isoformat()))
    if packet is not None:put(d/'input.txt',instructions+'\n'+canonical(packet)+'\n')
    initial=[Visible(snapshot).target] if kind=='navigation' else []
    save(d/'state.json',{'visited':initial,'done':False})
    index_data[key]=ticket;save(index,index_data)
    return ticket
def prepare_four(manifest, modes):
    tasks={}
    for g in manifest['groups']:
        s=ROOT/manifest['base']/g['split']/g['group']/'snapshot';v=Visible(s)
        for mode in modes:
            key=f"{mode}-{g['group']}"
            if mode=='qa':tk=register(key,'static',QA,v.static('qa'))
            elif mode=='self':tk=register(key,'static',FORMAT,v.static('self'))
            elif mode in ('general','structured'):tk=register(key,'navigation',GENERAL if mode=='general' else STRUCT,snapshot=s,budget=8)
            else:raise ValueError(mode)
            tasks[key]=tk
    return tasks
