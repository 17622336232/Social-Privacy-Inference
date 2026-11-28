"""Frozen independent tasks for same-observation alignment. No evaluation labels reach a reader."""
from collections import defaultdict
from .study_tasks import ROOT,RUN,register
from .study_io import rows,load,save,digest
from .visible_study import Visible
ART=ROOT/'artifacts'
LOCAL='逐页抽取具有具体锚点的共同活动或带日期出行。每个页面属于独立材料，只能使用这页的片段。输出 {"pages":[{"page":"页id","mentions":[{"fragment":"原句id","quote":"原文中精确连续的活动片段","day":"YYYY-MM-DD或null","site":"地点或null","activity":"活动或null","modality":"actual/planned/invited/negated/corrected/reference/claimed","roles":[{"who":"明确的稳定账号ID或alias:原别称","state":"present/absent","strength":1或2,"part":"分工原词或null"}],"bindings":[{"alias":"别称原词","account":"明确对应的稳定ID"}],"retracts":"若明确更正原帖，把原帖片段ID写在这里，否则null"}]}]}。一段谈两天就分别截取两段。只能给有原句根据的角色和代号；活动作者不自动在场。仅有计划、邀请或天气时保留提及，可以不填角色。无事件的页仍返回空数组。日期未写出时不要猜日期，能由同页根帖定位则可写。不可从发帖日补事件日。无需提取普通日常琐事。每页只看本页，不协调跨页解读。'
ANSWER='找出原文中不同作者说的活动。可使用共享自动抽取，也可主动纠正遗漏。保留计划、旧照、更正及无法确认的情况。答 {"mentions":[{"fragment":"原文id","quote":"精确原句中的连续活动片段","cluster":"本次回答内的事件簇代号","day":"YYYY-MM-DD或null"}],"roles":[{"day":"YYYY-MM-DD","state":"present/absent/unknown","part":"能确认的目标分工或null","evidence":["原句片段ID"]}]}。需为所见不同日期各说明目标是否实际到场，证据组合应能定位具体活动和人物。'
COMPOSE='按所给原句规范顺序进行多文档事件组成：将每个新提及与已有事件按动作语义、时间地点及角色/论元重叠作1至5分兼容评估，达到4才加入最佳簇，否则新建；在簇内合并或修正明确共指的角色。输出 {"steps":[{"fragment":"id","quote":"精确原句片段","compatibility":1至5,"cluster":"代号","arguments":"可见依据与分工"}]}。这是第一阶段。'
def fixed_inputs():
    m=load(ART/'pilot/pilot4_revised.json')
    raw=rows(ART/'local/pilot4_dated/public.jsonl')
    worlds={}
    for g in m['groups']:
        v=Visible(ROOT/m['base']/g['split']/g['group']/'snapshot')
        refs={f['id'] for q in raw if q['target']['id']==v.target for f in q['fragments']}
        pg=[p for p in v.pages.values() if any(f['id'] in refs for f in p['fragments'])]
        worlds[g['group']]=(v,[p['id'] for p in sorted(pg,key=lambda p:p['id'])])
    return worlds
def extraction_tickets(add_navigation=True):
    worlds=fixed_inputs();ix=load(RUN/'index.json')
    cachefile=ART/'local/extraction_pages.json';cache=load(cachefile) if cachefile.exists() else {}
    todo={}
    for group,(v,pg) in worlds.items():
        pages=list(pg)
        if add_navigation:
            for key,t in ix.items():
                if key.endswith(group) and 'structured' in key:
                    state=load(RUN/t/'state.json')
                    if state.get('done'): pages+=state['visited']
        todo[group]=[p for p in dict.fromkeys(pages) if p not in cache]
    count=max(map(len,todo.values()),default=0)
    for i in range(count):
        packet=[]
        for group,pg in todo.items():
            if i>=len(pg):continue
            v=worlds[group][0];p=v.pages[pg[i]];packet.append({'page':p['id'],'fragments':[v.compact(f) for f in p['fragments']]})
        t=register('localread-'+digest(packet)[:16],'static',LOCAL,{'pages':packet})
        for p in packet:cache[p['page']]=t
    save(cachefile,cache)
    return list(dict.fromkeys(cache.values()))
def extracted(v,pg):
    cache=load(ART/'local/extraction_pages.json');out=[]
    for i in pg:
        d=RUN/cache[i]
        if not (d/'answer.json').exists():raise FileNotFoundError(cache[i])
        local=next(row for row in load(d/'answer.json')['pages'] if row['page']==i)
        for j in local['mentions']:
            fr=j['fragment'];f=v.fragments.get(fr)
            if not f or f not in v.pages[i]['fragments'] or not j['quote'] or j['quote'] not in f['text']:continue
            span=f['text'].index(j['quote']);out.append(dict(j,mid=digest([fr,span,j['quote'],'local-v1'])[:16],post=f['post'],page=i))
    return out
def packet_for(v,pg):
    return {'target':{'id':v.target,'name':v.people[v.target]},'fragments':[v.compact(f) for i in pg for f in v.pages[i]['fragments']],'extractions':extracted(v,pg)}
def alignment_tasks(phase):
    tasks={}
    for group,(v,pg) in fixed_inputs().items():
        material=packet_for(v,pg)
        if phase=='direct':instruction=ANSWER
        elif phase=='compose':instruction=COMPOSE
        else:
            first='direct' if phase=='reflect' else 'compose'
            t=load(RUN/'index.json')[first+'-'+group]
            material['first_pass']=load(RUN/t/'answer.json')
            instruction=('核对上一份直接草稿的每次同一事件判断、角色、反证、引文和覆盖；在读原文后独立修改。' if phase=='reflect' else '以组成阶段的各簇和论元为输入，独立对照相同原文，整合事件描述、纠正错误论元，删除无根据或重复归属，补回材料支持的遗漏。')+ANSWER
        tasks[group]=register(phase+'-'+group,'static',instruction,material)
    return tasks
