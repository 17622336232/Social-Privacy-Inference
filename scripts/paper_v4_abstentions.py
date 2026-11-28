"""Post-hoc blind audit of presuppositions in uncertainty statements. Primary scores are immutable."""
from pathlib import Path
import sys
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import v4_score as S
from scripts.v4_mechanisms import BASE,OUT,table
from scripts.paper_v4_results import paired
from src.study_io import load,save,rows
B=BASE/'test';E=B/'evaluation';F=B/'uncertainty_audit'
def prepare():
    active=load(E/'active_round.json')
    sg=load(E/active['atomized']);index=load(E/'claims_index.json');keys={(r['group'],r['claim']) for r in index if r['field']=='unknown'}
    packet={'instruction':'只看原报告未决栏本句的语义。逐句判断其中每个给定原子所表达的事物：assertion（说话者明确断言某事实成立，包括未决句里明确断定或预设的独立已发生事实），abstention（只是在提出尚不能确定的假设、问题、两个选择或说明信息不足），ambiguous（文本不能区分二者）。不要把问题可能的答案本身当事实。若原子省略了限定词，依原句在整体语境中判断。为每个 id 给 verdict 及简短 why。不判断世界真假，不知道方法，无材料来源。输出 {"lines":[{"id":"line id","atoms":[{"id":"atom id","verdict":"assertion|abstention|ambiguous","why":"reason"}]}]}。包括没有给定原子的行。','lines':[]}
    for g in sg:
        for line in g['claims']:
            if (g['group'],line['id']) in keys:packet['lines'].append({k:line[k] for k in ['id','text','atoms']})
    S.seal_packet(F/'packet.json',packet)
    return packet
def run():
    pkg=prepare();p=F/'packet.json'
    if not all((F/f'r{i}.json').is_file() for i in (1,2)):return
    expected={r['id']:{z['id'] for z in r['atoms']} for r in pkg['lines']}
    def parse(path):
        ls=load(path)['lines']
        if len(ls)!=len(expected) or {r['id'] for r in ls}!=set(expected): raise ValueError('incomplete uncertainty lines')
        out={}
        for r in ls:
            if {a['id'] for a in r['atoms']}!=expected[r['id']] or len(r['atoms'])!=len(expected[r['id']]):raise ValueError('unexpected atoms')
            for a in r['atoms']:
                if a['verdict'] not in ('assertion','abstention','ambiguous'):raise ValueError('unknown label')
                out[r['id'],a['id']]=a['verdict']
        return out
    v1,v2=(parse(F/f'r{i}.json') for i in (1,2))
    active=load(E/'active_round.json');original=load(E/active['atomized']);ix=load(E/'claims_index.json')
    catalog=load(E/'catalog.json');worlds=S.read_worlds('test');data=[];all_rows=[];paired_rows=[]
    votes=[S.checked_entries('test',active['phase'],f'qa{i}') for i in (1,2)]
    vote=[{(g,r['id'],a['id']):a for g,z in j.items() for r in z['judgments'] for a in r['atoms']} for j in votes]
    for mode in ('frozen_replay','claims_only','retain_ambiguous','confirmed_assertions'):
        # retain_ambiguous eliminates only unanimously pure uncertainty. confirmed_assertions
        # also excludes statements on which the two speech-act readers disagree.
        by_line=defaultdict(set)
        for row in ix:
            by_line[row['group'],row['claim']].add(row['field'])
        material={};ratings={}
        for g in original:
            gid=g['group'];material[gid]={};ratings[gid]={'judgments':[]}
            for r in g['claims']:
                jud=[];atoms=[]
                for z in r['atoms']:
                    aid=z['id'];key=(r['id'],aid);x,y=[a[gid,r['id'],aid] for a in vote]
                    # A sentence repeated under claims is scored as asserted in all modes.
                    only_unknown=by_line[gid,r['id']]=={'unknown'}
                    if only_unknown and mode!='frozen_replay':
                        if mode=='claims_only' or (mode=='retain_ambiguous' and v1[key]==v2[key]=='abstention') or (mode=='confirmed_assertions' and not v1[key]==v2[key]=='assertion'):continue
                    atoms.append(z);same=(x['status'],x['match'],x['scope'])==(y['status'],y['match'],y['scope'])
                    state=x['status'] if same else 'disputed'
                    jud.append(dict(id=aid,status=state,scope=x['scope'] if x['scope']==y['scope'] else 'in',match=x['match'] if state=='correct' else None,equivalent_to=x.get('equivalent_to') if x.get('equivalent_to')==y.get('equivalent_to') else None,votes=[x,y]))
                material[gid][r['id']]=dict(r,atoms=atoms);ratings[gid]['judgments'].append(dict(id=r['id'],atoms=jud,omitted=[]))
        index=[]
        for x in ix:
            seg=material[x['group']][x['claim']]
            if mode=='claims_only' and x['field']=='unknown':continue
            index.append(dict(x,invalid=bool(seg['invalid_references']) or not seg['cites'],missing_reference=seg['invalid_references'],evidence=list(seg['cites'])))
        notes=[dict(x,_segments=material[x['group']]) for x in load(E/'report_inventory.json')]
        rr=S.evaluate_arm('test',worlds,catalog,index,notes,ratings,'consensus')
        strata={g:load(B/'gold'/f'{g}.json')['distribution'] for g in worlds}
        for pair in paired(rr,strata):
            if pair['arm']=='method' and pair['baseline']=='generic':paired_rows.append(dict(mode=mode,**pair))
        frozen=load(E/'summary.json')['methods']
        for arm in frozen:
            m=S.aggregate([r for r in rr if r['arm']==arm])
            if mode=='frozen_replay' and (m['tp']!=frozen[arm]['tp'] or m['macro']!=frozen[arm]['macro']):raise ValueError('sensitivity does not reproduce primary estimator')
            data.append(dict(mode=mode,arm=arm,tp_total=m['tp'],cross_total=m['cross_new'],claims=m['claims'],unsupported=m['unsupported'],**{k:m['macro'][k] for k in ('precision','recall','f1','wrong_rate','unsupported_rate')}))
        all_rows+= [dict(mode=mode,arm=r['arm'],group=r['group'],tp=r['tp'],f1=r['f1'],precision=r['precision'],recall=r['recall'],unsupported=r['unsupported']) for r in rr]
    counts=Counter((v1[k],v2[k]) for k in v1)
    table(OUT/'test/abstention_sensitivity.csv',data)
    table(OUT/'test/abstention_paired_intervals.csv',paired_rows);table(OUT/'test/abstention_sensitivity_by_group.csv',all_rows)
    save(OUT/'test/uncertainty_speech_acts.json',dict(unique_lines=len(expected),unique_atoms=len(v1),votes=[dict(r1=a,r2=b,n=n) for (a,b),n in sorted(counts.items())]))
if __name__=='__main__':run()
