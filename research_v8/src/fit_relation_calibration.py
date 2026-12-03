"""World-grouped development calibration and equally calibrated controls.

Never fits on selection/confirmation labels. The output is a fitted model, not
a training-free inference rule. Leave-one-world-out scores guide development;
they are not a fresh confirmation after hyperparameter selection.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
from collections import defaultdict
from public_relation_features import FEATURE_NAMES,fit_contact_calibrator,calibrated_score,extract_features
from evaluation_metrics import relation_metrics
from experiment_io import write_new

DEVELOPMENT={'w01','w02','w03','w04'}
L2_VALUES=[.1,1.,10.]
THRESHOLDS=[i/20 for i in range(1,20)]

def feature_mode(rows,mode):
    result=copy.deepcopy(rows)
    if mode=='score_only':
        for r in result:r['features']={f:0.0 for f in FEATURE_NAMES}
    return result

def fit(rows,mode,l2):
    m=fit_contact_calibrator(feature_mode(rows,mode),l2=l2,use_model=mode!='features_only')
    m['mode']=mode
    if mode=='score_only' and m['weights'][1]<0:
        # A monotone scalar calibration must not reverse the LLM's ranking.
        m['weights'][1]=0.;m['monotone_projection_applied']=True
    else:m['monotone_projection_applied']=False
    return m

def score_row(row,model):
    features={f:0.0 for f in FEATURE_NAMES} if model['mode']=='score_only' else row['features']
    return calibrated_score(row['model_score'],features,model)

def threshold_choice(rows):
    options=[relation_metrics(rows,t) for t in THRESHOLDS]
    def key(m):return (m['f1'] if m['f1'] is not None else -1,m['precision'] if m['precision'] is not None else -1,-abs(m['threshold']-.5),m['threshold'])
    return max(options,key=key),options

def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);p.add_argument('--output-dir',required=True);args=p.parse_args()
    manifest=json.loads(Path(args.manifest).read_text());worlds=manifest['worlds'];out=Path(args.output_dir)
    if not worlds or any(w['world_id'] not in DEVELOPMENT for w in worlds):raise ValueError('only registered development worlds may supply fit labels')
    if len({w['world_id'] for w in worlds})!=len(worlds):raise ValueError('world variants must not count as independent units')
    if len(worlds)<3:raise ValueError('at least three development worlds for this grouped calibration analysis')
    by_arm=defaultdict(list);hashes={}
    for item in worlds:
        wid=item['world_id'];packet=json.loads(Path(item['packet']).read_text());truth=json.loads(Path(item['truth']).read_text())
        assert packet['world_id']==truth['world_id']==wid
        feature_data=extract_features(packet,permutations=64,seed=20261203)
        fm={(r['source_id'],r['target_id']):r['features'] for r in feature_data['entries']}
        for arm,path in item['predictions'].items():
            pred=json.loads(Path(path).read_text());assert pred['world_id']==wid
            pm={(r['source_id'],r['target_id']):r for r in pred['relations']}
            for g in truth['pairs']:
                pair=(g['source_id'],g['target_id'])
                by_arm[arm].append({'world_id':wid,'source_id':pair[0],'target_id':pair[1],
                                    'label':int(g['label']),'model_score':pm[pair]['acquaintance_score'],'features':fm[pair]})
            hashes[path]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for key in ['packet','truth']:hashes[item[key]]=hashlib.sha256(Path(item[key]).read_bytes()).hexdigest()
    records=[];fitted=[]
    for arm,rows in sorted(by_arm.items()):
        for mode in ['score_only','score_features','features_only']:
            if mode=='features_only' and arm!=sorted(by_arm)[0]:continue
            name='public_features_only' if mode=='features_only' else arm+'__'+mode
            candidates=[]
            for l2 in L2_VALUES:
                oof=[];folds=[]
                for held in sorted({r['world_id'] for r in rows}):
                    train=[r for r in rows if r['world_id']!=held];test=[r for r in rows if r['world_id']==held]
                    model=fit(train,mode,l2)
                    assert held not in model['training_world_ids']
                    scored=[{**r,'score':score_row(r,model)} for r in test];oof.extend(scored)
                    folds.append({'held_out_world':held,'training_worlds':model['training_world_ids'],'metrics':relation_metrics(scored)})
                threshold,all_thresholds=threshold_choice(oof)
                aps=[f['metrics']['ap'] for f in folds if f['metrics']['ap'] is not None]
                candidate={'l2':l2,'macro_world_ap':sum(aps)/len(aps) if aps else 0.,'chosen_threshold':threshold,
                           'threshold_grid':all_thresholds,'folds':folds,'out_of_fold_rows':oof}
                candidates.append(candidate)
            chosen=max(candidates,key=lambda c:(c['macro_world_ap'],c['chosen_threshold']['f1'] or 0,-abs(c['l2']-1.)))
            final=fit(rows,mode,chosen['l2']);final['deployment_threshold']=chosen['chosen_threshold']['threshold']
            final['source_arm']=arm;final['development_candidate_name']=name
            path=out/(name+'.fit.json');write_new(path,final);fitted.append({'name':name,'fit_path':str(path.resolve())})
            records.append({'name':name,'chosen_l2':chosen['l2'],'chosen_threshold':final['deployment_threshold'],
                            'macro_world_ap':chosen['macro_world_ap'],'oof_metrics':chosen['chosen_threshold'],
                            'development_candidates':candidates})
    write_new(out/'development_calibration_report.json',{'world_ids':sorted({w['world_id'] for w in worlds}),
        'input_sha256':hashes,'l2_grid':L2_VALUES,'threshold_grid':THRESHOLDS,'records':records,'fitted':fitted,
        'scope':'Fitted development analysis with world-grouped out-of-fold predictions. Hyperparameters selected on these folds; final superiority must be tested on separate selection/confirmation worlds. Every arm has a score-only calibration control.'})
    print(json.dumps({'fits':fitted,'summary':[{k:v for k,v in x.items() if k!='development_candidates'} for x in records]},ensure_ascii=False))

if __name__=='__main__':main()
