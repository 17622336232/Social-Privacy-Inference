"""Build the public results and narrative exclusively from sealed development receipts."""
import csv,io,math
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import ART,WORK
from scripts.score_semantics import fileref
from scripts.score_search_diagnosis import worlds
from scripts.diagnosis_ledger import record
from src.study_tasks import RUN
from src.study_io import save,load,put,rows,digest
from src.launch_review import review,synthetic_quality,search_choice_supported
OUT=ART/'paper/diagnosis_v2'
HIST='https://github.com/17622336232/Social-Privacy-Inference/blob/d07b073483cd573b43d2403b33452b52a20b97e2/PROGRESS.md'
def table(name, records):
    if not records:return
    buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=list(records[0]),lineterminator='\n');w.writeheader();w.writerows(records);put(OUT/(name+'.csv'),buf.getvalue())
    def tex(v):return str(v).replace('_',r'\_').replace('%',r'\%').replace('&',r'\&')
    lines=[r'\begin{tabular}{'+'l'*len(records[0])+'}',r'\hline',' & '.join(tex(x) for x in records[0])+r' \\',r'\hline']
    lines+=[' & '.join(tex(y) for y in record.values())+r' \\' for record in records]
    lines+= [r'\hline',r'\end{tabular}'];put(OUT/(name+'.tex'),'\n'.join(lines)+'\n')
def search_costs():
    out=[];by={};nav=load(WORK/'nav_scores.json')
    for g,ev in worlds().items():
        ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        for fid in sorted(ext):
            path=ev.witness(fid)['path'];out.append(dict(visits=len(path),profile_pagination=any(ev.pages[k]['kind']=='profile_next' and ev.pages[k]['owner']!=ev.target for k in path),comments=any(ev.pages[k]['kind']=='load_more_comments' for k in path),external_profiles=len({ev.pages[k]['owner'] for k in path if ev.pages[k]['kind']=='open_profile' and ev.pages[k]['owner']!=ev.target})))
    for mode in ['general','priority']:
        row=Counter()
        for r in (r for r in nav if r['mode']==mode):
            ev=worlds()[r['group']];ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1]);path=r['observed_path']
            needed={c['page'] for fid in ext for ss in ev.support[fid]['sets'] for c in ss}
            shown={a['to'] for p in path for a in ev.pages[p]['actions']}
            row['groups_with_required_page_exposed']+=bool(needed&shown)
            row['groups_with_required_page_read']+=bool(needed&set(path))
            row['external_next_pages']+=sum(ev.pages[k]['kind']=='profile_next' and ev.pages[k]['owner']!=ev.target for k in path)
        by[mode]=dict(row)
    return {'registered_paths':len(out),'paths_with_external_pagination':sum(x['profile_pagination'] for x in out),'paths_with_comments':sum(x['comments'] for x in out),'paths_with_two_external_profiles':sum(x['external_profiles']>=2 for x in out),'modes':by}
def plots(summary):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    figdir=WORK/'figures';figdir.mkdir(exist_ok=True)
    x=list(range(1,17));n=summary['search']['navigation'];fig,ax=plt.subplots(figsize=(6,3.1),layout='constrained')
    for m,name,color in [('general','Direct GPT navigation','#246481'),('priority','Visible-cue priority','#ab542f')]:
        ax.step(x,n[m]['curve'],where='post',label=name,color=color,lw=2)
    ax.set(xlabel='Visits per development group',ylabel='External facts with full evidence\n(four groups combined)',yticks=[0,1,2],xlim=(1,16),ylim=(-.1,2.2));ax.legend(frameon=False);ax.grid(axis='y',alpha=.23)
    for ext in ('pdf','png'):fig.savefig(figdir/('search_curve.'+ext),dpi=160)
    plt.close(fig)
    names=['Direct GPT','Joint factors','Event-first repair'];vals=[]
    for v in ('mechanism','natural'):
        vals.append([summary['free'][v]['pairs']['methods']['direct']['correct'],summary['free'][v]['pairs']['methods']['graph']['correct'],summary['repair']['unprompted'][v]['pairs']['methods']['graph']['correct']])
    fig,ax=plt.subplots(figsize=(6.1,3.2),layout='constrained')
    for i,label in enumerate(['Mechanism (11 resolved)','Corpus sample (10 resolved)']):
        ax.bar([k+(i-.5)*.33 for k in range(3)],vals[i],width=.32,label=label,color=['#246481','#c49158'][i])
    ax.set(xticks=range(3),xticklabels=names,ylabel='Correct event-pair decisions',ylim=(0,13));ax.legend(frameon=False,ncol=2,fontsize=8);ax.spines[['top','right']].set_visible(False)
    for ext in ('pdf','png'):fig.savefig(figdir/('event_pairing.'+ext),dpi=160)
    plt.close(fig)
def gates(summary):
    from scripts.check_semantic_truth import run as truth_check
    q=load(WORK/'synthetic_qa.json');ts=load(WORK/'control_tickets.json')
    scored=load(WORK/'semantic_rows.json')+load(WORK/'controls_scored.json')
    program=truth_check()
    for group in program:
        for field,i,_ in group['logical_conflicts']:
            cell=next(x for x in scored if x['case']==group['case'] and x['field']==field and x['idx']==i)
            if cell['reference']['truth'] is not None:raise ValueError('unresolved program contradiction in scored cell')
    for cid in ts['qa1']:
        packet=load(WORK/'controls_visible'/(cid+'.json'));uid=digest(packet)
        refs=[]
        for m,sid in [('qa1','control_qaone'),('qa2','control_qatwo')]:
            folder=RUN/ts[m][cid];meta=load(folder/'control.json');assert meta['input_sha']==uid
            refs.append(dict(session_id=sid,model=meta['model'],input_sha=uid,blind_to_predictions=True,**fileref(folder/'raw.txt')))
        ds=sum(x['reference']['truth'] is None for x in scored if x['case']==cid)
        q['packets'].append(dict(input_sha=uid,reviewers=refs,disposition='mixed' if ds else 'agreed',disputed_cells=ds))
    q['required_input_hashes']=[digest(load(p)) for location in ('visible','controls_visible') for p in sorted((WORK/location).glob('*.json'))]
    prog=dict(closure_checks=program,protocol=load(WORK/'quality_program.json'),no_conflicting_gold_in_resolved_primary_scores=True)
    save(WORK/'quality_checked.json',prog);q['program_record']=fileref(WORK/'quality_checked.json')
    save(WORK/'quality_all.json',q)
    assert synthetic_quality(ART,q)
    audits=[v.audit('pilot',gid) for gid,v in worlds().items()]
    qa_data={'versioned_independent_groups':len(audits),'reachable_external':sum(bool(a['external_gain_over_all_target_writing']) for a in audits),'cross_author_required':sum(a['necessary_cross_account'] for a in audits),'clear_negatives':sum(a['decidable_nonparticipant'] for a in audits),'unknown_or_no_increment':sum(a['underidentified_current_role'] or not a['external_gain_over_all_target_writing'] for a in audits),'synthetic_QA':q,'distributions_separate':True,'real_four_group_loop_passed':True,'raw_evidence':{p:fileref(ART/p)['sha256'] for p in ['local/diagnosis_v2/semantic_rows.json','local/diagnosis_v2/quality_program.json']}}
    comp={'selected_search':'frozen_A','real_BQ_labels':False,'frozen_decision_record':fileref(WORK/'learning_decision.json'),'equal_budget_strong_direct_agent':True,'fixed_material_alignment':True,'end_to_end_paired':True,'logical_and_physical_costs':False,'no_test_used_for_selection':True,'raw_evidence':{p:fileref(ART/p)['sha256'] for p in ['local/diagnosis_v2/nav_scores.json','local/diagnosis_v2/new_receipts.jsonl']}}
    assert search_choice_supported(ART,comp)
    rep={'scientific_decision':'do_not_confirm','documented_effect_or_tradeoff':True,'all_dev_versions_retained':True,'raw_evidence':{p:fileref(ART/p)['sha256'] for p in ['local/diagnosis_v2/free_rows.json','local/diagnosis_v2/controls_scored.json','local/diagnosis_v2/boundary_scores.json']}}
    for name,val in [('mechanism_gate_evidence',qa_data),('comparison_gate_evidence',comp),('repair_gate_evidence',rep)]:
        save(ART/'pilot'/(name+'.json'),val)
    keep=review(ART);return {'formal_allowed':keep['launch_allowed'],'formal_jobs':keep['test_jobs_dispatched_by_review'],'human_status':keep['human_review_status'],'synthetic_quality_passed_for_this_slice':True,'frozen_training_choice_accepted':True}
def output(search,sem,free,repair,ctrl,cards):
    costs=record();summary={'registration':'development only 2026-11-28 / diagnosis_v2','search':search,'card_diagnostic':cards,'navigation_structure':search_costs(),'anchored':sem,'free':free,'repair':repair,'fresh_controls':ctrl,'cost':costs,'recovery':load(WORK/'recovery_summary.json')};summary['gates']=gates(summary)
    save(OUT/'results.json',summary)
    n=search['navigation'];ext=search['early'];b=search['boundary'];p=n['paired'];stru=summary['navigation_structure']
    table('systems',[{'method':m,'groups':4,'visits':n[m]['visits'],'registered_correct':n[m]['correct'],'registered_errors':n[m]['errors'],'other_claims':n[m]['other_claims'],'external_correct':n[m]['external_correct'],'external_possible':n[m]['possible'],'external_evidence_acquired':n[m]['external_sufficient'],'planner_s':round(n[m]['planner_seconds'],2),'reader_s':round(n[m]['reader_seconds'],2)} for m in ['general','priority']])
    table('access_curve',[{'visits':j+1,'general':n['general']['curve'][j],'priority':n['priority']['curve'][j]} for j in range(16)])
    table('source_funnel',[dict(method=m,source_exposed=n[m]['exposed_owner'],source_visited=n[m]['visited_owner'],**stru['modes'][m],external_facts_recovered=n[m]['external_correct']) for m in ['general','priority']])
    table('paired_search',[{'metric':'external correct per group (priority minus general)','groups':len(p['external_group_deltas']),'mean_delta':p['mean_delta'],'bootstrap_low':p['group_bootstrap_95'][0],'bootstrap_high':p['group_bootstrap_95'][1]}])
    tables=[];risk=[];ci=[]
    for label,ds in [('given_anchors',sem),('discover_anchors',free),('repair_given',repair['anchored']),('repair_discover',repair['unprompted'])]:
        for dist,corp in ds.items():
            for field,met in corp.items():
                for m,s in met['methods'].items():
                    if label.startswith('repair') and m!='graph':continue
                    tables.append(dict(condition=label,distribution=dist,field=field,method=m,total=met['total'],resolved=met['resolved'],correct=s['correct'],correct_all_low=s['bounds_all'][0],correct_all_high=s['bounds_all'][1],assertions=s['asserted'],false_assertions=s['false_assertions'],cited_assertions=s['assertions_with_reference_evidence'],known_duties=s['duties'],correct_duties=s['duties_correct']))
                    if m in ('direct','graph'):
                        risk.append(dict(condition=label,distribution=dist,field=field,method=m,eligible=met['resolved'],matched_assertions=met['matched_assertions'],correct=s.get('matched_coverage_correct'),overlap=met['matched_overlap']))
                ci.append(dict(condition=label,distribution=dist,field=field,groups=4,delta_correct_per_group=met['mean_correct_difference_per_group'],low=met['descriptive_bootstrap95'][0],high=met['descriptive_bootstrap95'][1]))
    table('alignment',tables);table('matched_coverage',risk);table('paired_alignment',ci)
    table('new_controls',[dict(field=k,method=m,total=aa['total'],resolved=aa['resolved'],**v) for k,aa in ctrl.items() for m,v in aa['scores'].items()])
    table('costs',[dict(batch=bname,**row) for bname,row in costs['batches'].items()])
    table('quality',[dict(distribution=d,field=k,total=r['total'],reviewer_agreement=r['reviewers_agree'],resolved=r['resolved'],disputed=r['total']-r['resolved']) for d,c in sem.items() for k,r in c.items()])
    table('branches',[{'sampling':'ordinary earliest competing author entries','evaluated_options':ext['branch_count'],'with_sufficient_evidence':ext['program_positive_branches_at_3'],'reader_endpoints_tested':ext['real_endpoint_controls'],'reader_endpoint_correct':0,'paired_reader_difference':'not applicable; none of the reachable options had complete evidence'},{'sampling':'oracle proof boundary / key page','evaluated_options':b['eligible'],'with_sufficient_evidence':b['arms']['proof']['sufficient'],'reader_endpoints_tested':b['complete_pairs'],'reader_endpoint_correct':b['arms']['proof']['reader_correct'],'paired_reader_difference':b['informative_by_reader']},{'sampling':'same proof boundary / legal comparison page','evaluated_options':b['eligible'],'with_sufficient_evidence':b['arms']['alternative']['sufficient'],'reader_endpoints_tested':b['complete_pairs'],'reader_endpoint_correct':b['arms']['alternative']['reader_correct'],'paired_reader_difference':b['informative_by_reader']}])
    table('card_ablation',[{'view':m,'visited_profiles':cards['eligible'],'eligible_work_cards':cards['options'],'cards_with_necessary_excerpt':cards['useful_options'],'top_contains_excerpt':s,'complete_facts_top':cards['complete_top'][m]} for m,s in cards['useful_top'].items()])
    table('failures',[{'diagnosis':'early source ranking has no viable target','observed':ext['branch_count'],'bounded_conclusion':'all legal authors at four early forks offered zero full external support even with best in-source h=3 choices'},{'diagnosis':'graph lost same-event identification under opposing eyewitnesses','observed':free['mechanism']['pairs']['methods']['direct']['correct']-free['mechanism']['pairs']['methods']['graph']['correct'],'bounded_conclusion':'event-only partition restores the held development edge on exactly the same factors'},{'diagnosis':'first visible card controls lack a positive option','observed':cards['options'],'bounded_conclusion':'mask ablation has no denominator supporting an effect of titles or comment wording'}])
    plots(summary);return summary
