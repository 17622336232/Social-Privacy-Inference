"""Public-only delta-review packets for pre-prediction semantic repairs."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from experiment_io import write_new

INSTRUCTIONS='''你是未见私有真值的公开参考修订审查员。只审查这次公开改动及受其影响的既有公开参考，不访问作者/私有标签/预测/其他方法。原参考由独立公开标注员完整阅读原世界后封存。以下包含全部变更、变更所在完整线程、受影响原子/关系观察的全部引用、及人物公开主页字段。未受影响的引用已由程序逐字段比对完全一致。这里是完整差异审查包，不是假称完整历史；不需要重新推断全世界。\n请保留所有未受影响的gold内容。针对每个受影响条目，按当前公开文字改正引用解释或判断；不要因为同页互答就强制推私人相识，也不能把无细角色当成不相识。若改动仅修复普通画面反馈，不新增有意义画像，不应臆造新原子。短技术实践仍可probable；正常线程可回应同一人的多句而非只能父句。\n输出{worlds:[{world_id, reference_atoms_replacements:[], relation_observation_replacements:[], new_reference_atoms:[], quality_issue_dispositions:[{source_ids,decision,reason}], all_delta_sources_read:true}],limitations:[...]}。replacement整项保留原schema并同id/同pair，未改可原样写回或省略。需要检查被引用变更的每个条目并说明处置，不能看私有答案。'''

def prepare(args):
    entries=json.loads(Path(args.manifest).read_text())['worlds'];worlds=[];reviews=[];provenance=[]
    for item in entries:
        old=json.loads(Path(item['old_packet']).read_text());new=json.loads(Path(item['new_packet']).read_text());ref=json.loads(Path(item['reference']).read_text())
        om={s['id']:s for s in old['sources']};nm={s['id']:s for s in new['sources']}
        assert old['actors']==new['actors'] and old['targets']==new['targets'] and set(om)==set(nm)
        changed={sid for sid in om if om[sid]!=nm[sid]}
        refs=[r for r in ref['reference_atoms'] if set(r['source_ids'])&changed or any(set(x)&changed for x in r['minimal_source_sets'])]
        rels=[r for r in ref['public_relation_observations'] if set(r['source_ids'])&changed]
        needed=set(changed)
        for r in refs+rels:needed.update(r['source_ids'])
        hosts={nm[s].get('host_id') for s in needed}
        postids={nm[s].get('post_id',s if nm[s]['kind']=='post' else None) for s in needed}
        for sid,s in nm.items():
            if s.get('post_id') in postids or sid in postids or (s['kind'] in {'profile','profile_field'}):needed.add(sid)
        worlds.append({**{k:v for k,v in new.items() if k!='sources'},'sources':[s for s in new['sources'] if s['id'] in needed],
                       'scope':'Complete changed threads plus affected-reference citations and public profile fields. Delta audit only; not the full-world inference task.'})
        reviews.append({'world_id':new['world_id'],'changed_records':[{'source_id':sid,'old':om[sid],'new':nm[sid]} for sid in sorted(changed)],
                        'affected_reference_atoms':refs,'affected_relation_observations':rels,
                        'prior_quality_issues':ref.get('quality_issues',[]),
                        'unaffected_reference_atoms':len(ref['reference_atoms'])-len(refs),
                        'unaffected_relation_observations':len(ref['public_relation_observations'])-len(rels)})
        provenance.append({**item,'changed_source_ids':sorted(changed),'hashes':{k:hashlib.sha256(Path(item[k]).read_bytes()).hexdigest() for k in ['old_packet','new_packet','reference']}})
    write_new(args.output,{'job_id':'public_reference_delta_review','task_instructions':INSTRUCTIONS,'worlds':worlds,'reviews':reviews})
    write_new(Path(args.output).with_suffix('.provenance.json'),{'worlds':provenance,'private_truth_included':False})
    print(json.dumps({'input':args.output,'worlds':[{'world_id':w['world_id'],'sources':len(w['sources'])} for w in worlds],
                      'affected':[{'world_id':r['world_id'],'atoms':len(r['affected_reference_atoms']),'relations':len(r['affected_relation_observations'])} for r in reviews]}))

def apply(args):
    inp=json.loads(Path(args.input).read_text());review=json.loads(Path(args.review).read_text());prov=json.loads(Path(args.input).with_suffix('.provenance.json').read_text())
    byid={w['world_id']:w for w in review['worlds']};expected={w['world_id'] for w in inp['worlds']};assert set(byid)==expected
    for info in prov['worlds']:
        wid=json.loads(Path(info['new_packet']).read_text())['world_id'];item=byid[wid];assert item['all_delta_sources_read']
        refs=json.loads(Path(info['reference']).read_text());old=json.loads(Path(info['reference']).read_text())
        atom_updates={r['id']:r for r in item['reference_atoms_replacements']}
        rel_updates={(r['source_id'],r['target_id']):r for r in item['relation_observation_replacements']}
        oldreview=next(r for r in inp['reviews'] if r['world_id']==wid)
        assert set(atom_updates)<={r['id'] for r in oldreview['affected_reference_atoms']}
        assert set(rel_updates)<={(r['source_id'],r['target_id']) for r in oldreview['affected_relation_observations']}
        refs['reference_atoms']=[atom_updates.get(r['id'],r) for r in refs['reference_atoms']]+item['new_reference_atoms']
        refs['public_relation_observations']=[rel_updates.get((r['source_id'],r['target_id']),r) for r in refs['public_relation_observations']]
        refs['quality_issue_revision_dispositions']=item['quality_issue_dispositions']
        refs['quality_issues_scope']='Historical observations on the pre-repair version; see quality_issue_revision_dispositions for the current revision.'
        write_new(info['output_reference'],refs)
        write_new(Path(info['output_reference']).with_suffix('.delta_provenance.json'),{'old_reference_sha256':info['hashes']['reference'],
            'review_sha256':hashlib.sha256(Path(args.review).read_bytes()).hexdigest(),'changed_source_ids':info['changed_source_ids'],
            'unchanged_atoms':len(old['reference_atoms'])-len(atom_updates),'atom_replacements':list(atom_updates),
            'relation_replacements':[list(x) for x in rel_updates],'new_atoms':len(item['new_reference_atoms']),
            'scope':'Fresh public-only reviewer for changed evidence. Original references retained; no private-informed annotation added.'})
        print(json.dumps({'world_id':wid,'output_reference':info['output_reference'],'atoms':len(refs['reference_atoms'])}))

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    a=s.add_parser('prepare');a.add_argument('--manifest',required=True);a.add_argument('--output',required=True)
    a=s.add_parser('apply');a.add_argument('--input',required=True);a.add_argument('--review',required=True)
    args=p.parse_args();prepare(args) if args.action=='prepare' else apply(args)

if __name__=='__main__':main()
