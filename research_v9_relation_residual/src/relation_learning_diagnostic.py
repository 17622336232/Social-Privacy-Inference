"""Post-hoc historical V8 relationship-learning diagnostic. No fresh predictors.
Fixed finite grids below are written before fitting. Outer LOOW, inner grouped CV.
All24 exposed worlds are historical development; no V9 confirmation claim.
"""
from pathlib import Path
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import sys,json,hashlib,collections,time
import numpy as np
import sklearn
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from sklearn.metrics import average_precision_score,roc_auc_score
import joblib
ROOT=Path(__file__).resolve().parents[1];V8=ROOT.parent/'research_v8';sys.path.insert(0,str(V8/'src'))
from public_relation_features import extract_features,FEATURE_NAMES
ARMS=['direct','graph_prompt','source_graph'];C_GRID=[0.1,1.0,10.0];DEPTH_GRID=[1,2];THRESHOLDS=np.arange(.05,1,.05).round(4);SEED=20261203;BOOTSTRAPS=2000
PRIVATE=ROOT/'private/relation_learning';REPORT=ROOT/'reports/RELATION_LEARNING_DIAGNOSTIC.json';HASHES={}
def read(p):
 p=Path(p);HASHES[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest();return json.loads(p.read_text())
def dump(p,o):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def metrics(y,p,d):
 y=np.asarray(y);d=np.asarray(d);tp=int(sum((y==1)&d));fp=int(sum((y==0)&d));fn=int(sum((y==1)&~d));tn=int(sum((y==0)&~d));return {'n':len(y),'positive':int(sum(y)),'tp':tp,'fp':fp,'fn':fn,'tn':tn,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.,'accuracy':(tp+tn)/len(y),'ap':float(average_precision_score(y,p)) if sum(y) else None,'auc':float(roc_auc_score(y,p)) if 0<sum(y)<len(y) else None}
def threshold(y,p):
 opts=[(t,metrics(y,p,p>=t)) for t in THRESHOLDS];return max(opts,key=lambda z:(z[1]['f1'],z[1]['precision'] or 0,-abs(z[0]-.5),z[0]))
def model(kind,param):
 if kind=='logistic':return make_pipeline(StandardScaler(),LogisticRegression(C=param,max_iter=1000,solver='lbfgs',random_state=SEED))
 return GradientBoostingClassifier(n_estimators=60,max_depth=param,min_samples_leaf=10,learning_rate=.05,random_state=SEED)
def weights(m,names):
 if hasattr(m,'named_steps'):
  s=m.named_steps['standardscaler'];l=m.named_steps['logisticregression'];return {'feature_names':names,'scaler_mean':s.mean_.tolist(),'scaler_scale':s.scale_.tolist(),'intercept_standardized':float(l.intercept_[0]),'coefficients_standardized':l.coef_[0].tolist(),'coefficients_original_units':(l.coef_[0]/s.scale_).tolist(),'intercept_original_units':float(l.intercept_[0]-np.sum(l.coef_[0]*s.mean_/s.scale_))}
 return {'feature_names':names,'feature_importances':m.feature_importances_.tolist(),'n_estimators':m.n_estimators,'max_depth':m.max_depth,'min_samples_leaf':m.min_samples_leaf,'learning_rate':m.learning_rate}
def main():
 start=time.time();PRIVATE.mkdir(parents=True,exist_ok=True);manifest=read(V8/'experiments/development_final_calibration_v1/manifest.json');development={w['world_id']:w for w in manifest['worlds']};inv=read(V8/'reports/COMPLETE_CORPUS_V82_INVENTORY.json');rows=[];worldrecords=[]
 for w in inv['worlds']:
  wid=w['world_id'];i=int(wid[1:]);packpath=V8/w['packet_path'];packet=read(packpath);truthpath=V8/f'data/evaluation/{wid}.private_relations.json';truth=read(truthpath);featuredata=extract_features(packet,permutations=64,seed=SEED);fm={(e['source_id'],e['target_id']):e['features'] for e in featuredata['entries']};pm={};paths={}
  for arm in ARMS:
   if wid in development:p=Path(development[wid]['predictions'][arm])
   else:
    stage='v82_selection_first' if i<=8 else 'v82_confirmation_first';p=V8/f'experiments/{stage}/{stage}_{wid}_{arm}/raw.json'
   pred=read(p);finish=read(p.parent/'finish.json');assert hashlib.sha256(p.read_bytes()).hexdigest()==finish['raw_sha256'];assert pred['world_id']==wid
   pm[arm]={(r['source_id'],r['target_id']):r['acquaintance_score'] for r in pred['relations']};paths[arm]=str(p)
  expected={(g['source_id'],g['target_id']) for g in truth['pairs']};assert len(expected)==30;assert all(set(pm[a])==expected for a in ARMS);assert set(fm)==expected
  for g in truth['pairs']:
   pair=(g['source_id'],g['target_id']);rows.append({'world_id':wid,'source_id':pair[0],'target_id':pair[1],'label':int(g['label']),'scores':{a:pm[a][pair] for a in ARMS},'features':fm[pair]})
  worldrecords.append({'world_id':wid,'packet':str(packpath),'truth':str(truthpath),'predictions':paths,'relation_rows':len(expected),'positives':sum(int(g['label']) for g in truth['pairs'])})
 assert len(worldrecords)==24 and len(rows)==720
 dump(PRIVATE/'input_rows.private.json',{'rows':rows,'worlds':worldrecords,'scope':'Synthetic historical relation labels and public numeric features; private diagnostic input, not predictor hints or public release.'})
 y=np.array([r['label'] for r in rows]);groups=np.array([r['world_id'] for r in rows]);worlds=sorted(set(groups));specs=[]
 for arm in ARMS:
  specs += [{'name':arm+'__raw_0_5','kind':'raw','arm':arm,'mode':'score'},{'name':arm+'__train_threshold','kind':'threshold','arm':arm,'mode':'score'},{'name':arm+'__logistic_score_only','kind':'logistic','arm':arm,'mode':'score'},{'name':arm+'__logistic_score_features','kind':'logistic','arm':arm,'mode':'score_features'},{'name':arm+'__boost_score_features','kind':'boost','arm':arm,'mode':'score_features'}]
 specs += [{'name':'public_features__logistic','kind':'logistic','arm':None,'mode':'features'},{'name':'public_features__boost','kind':'boost','arm':None,'mode':'features'}]
 policy={'outer_validation':'Leave exactly one world out,24folds','inner_validation':'4fold GroupKFold on23training worlds, deterministic world grouping; fit scaler within each inner training fold','logistic_C_grid':C_GRID,'boost_depth_grid':DEPTH_GRID,'boost_fixed':{'n_estimators':60,'learning_rate':.05,'min_samples_leaf':10},'threshold_grid':THRESHOLDS.tolist(),'selection_rule':'Choose model hyperparameter by highest pooled innerOOFAP; tie smaller C/depth. Choose threshold by highest innerOOFmicroF1, then precision, closeness to.5,higherthreshold. Outer held world never used.','score_transform':'Clipped logit of each saved acquaintance score, clip1e-6, except raw and train_threshold use original scores.','features':FEATURE_NAMES,'public_feature_parameters':{'permutations':64,'seed':SEED},'seed':SEED,'excluded_features':['world_id','source_id','target_id','source/evidence_ids','nicknames','hidden relation types','private seeds','heldout labels'],'no_repeated_optional_search':True,'model_specs':specs}
 dump(PRIVATE/'fixed_search_policy.json',policy)
 results={};oofrows=[];foldrecords=[]
 for spec in specs:
  name=spec['name'];kind=spec['kind'];arm=spec['arm'];p=np.empty(len(y));dec=np.empty(len(y),dtype=bool);folds=[]
  if spec['mode']=='features':names=list(FEATURE_NAMES)
  elif spec['mode']=='score':names=[arm+'_logit']
  else:names=[arm+'_logit']+list(FEATURE_NAMES)
  def vector(r):
   score=[float(np.log(np.clip(r['scores'][arm],1e-6,1-1e-6)/(1-np.clip(r['scores'][arm],1e-6,1-1e-6))))] if arm else []
   return ([] if spec['mode']=='features' else score)+([] if spec['mode']=='score' else [r['features'][n] for n in FEATURE_NAMES])
  X=np.array([vector(r) for r in rows]);raw=np.array([r['scores'][arm] for r in rows]) if arm else None
  for held in worlds:
   tr=np.flatnonzero(groups!=held);te=np.flatnonzero(groups==held);trainworlds=sorted(set(groups[tr]));assert held not in trainworlds;fold={'method':name,'held_out_world':held,'training_worlds':trainworlds,'training_n':len(tr),'test_n':len(te)}
   if kind=='raw':p[te]=raw[te];t=.5
   elif kind=='threshold':t,sel=threshold(y[tr],raw[tr]);p[te]=raw[te];fold['training_threshold_selection_metrics']=sel
   else:
    grid=C_GRID if kind=='logistic' else DEPTH_GRID;choices=[]
    for param in grid:
     inner=np.empty(len(tr))
     for a,b in GroupKFold(n_splits=4).split(X[tr],y[tr],groups[tr]):
      assert not(set(groups[tr][a])&set(groups[tr][b]));m=model(kind,param);m.fit(X[tr][a],y[tr][a]);inner[b]=m.predict_proba(X[tr][b])[:,1]
     t0,mt=threshold(y[tr],inner);choices.append({'param':param,'inner_ap':float(average_precision_score(y[tr],inner)),'threshold':float(t0),'inner_threshold_metrics':mt})
    chosen=max(choices,key=lambda q:(q['inner_ap'],-q['param']));param=chosen['param'];t=chosen['threshold'];m=model(kind,param);m.fit(X[tr],y[tr]);p[te]=m.predict_proba(X[te])[:,1];fold['inner_candidates']=choices;fold['chosen_param']=param;fold['learned_parameters']=weights(m,names)
    if kind=='boost':
     modelpath=PRIVATE/'models'/f'{name}__held_{held}.joblib';modelpath.parent.mkdir(exist_ok=True);joblib.dump(m,modelpath);fold['model_path_private']=str(modelpath);fold['model_sha256']=hashlib.sha256(modelpath.read_bytes()).hexdigest()
   dec[te]=p[te]>=t;fold['threshold']=float(t);fold['test_metrics']=metrics(y[te],p[te],dec[te]);folds.append(fold)
  full=metrics(y,p,dec);defined=[f['test_metrics']['ap'] for f in folds if f['test_metrics']['ap'] is not None];full['macro_world_ap']=float(np.mean(defined));full['ap_defined_worlds']=len(defined);full['independent_worlds']=24;full['per_world']={f['held_out_world']:f['test_metrics'] for f in folds};results[name]=full;foldrecords.extend(folds)
  for i,r in enumerate(rows):oofrows.append({'method':name,'world_id':r['world_id'],'source_id':r['source_id'],'target_id':r['target_id'],'true_label':r['label'],'oof_score':float(p[i]),'oof_decision':bool(dec[i]),'outer_fold':r['world_id']})
  print(json.dumps({'method':name,'f1':full['f1'],'ap':full['ap'],'macro_world_ap':full['macro_world_ap'],'precision':full['precision'],'recall':full['recall'],'elapsed':round(time.time()-start,1)}),flush=True)
 dump(PRIVATE/'outer_fold_models.private.json',{'policy':policy,'folds':foldrecords})
 dump(PRIVATE/'oof_predictions.private.json',{'rows':oofrows,'scope':'Every score from a model/threshold trained and selected without that world; rawGPT fixed comparison. Private historical diagnostic.'})
 # Descriptive paired world-cluster bootstrap of already frozenOOF decisions.
 # Shared training inLOOW means these intervals do not represent all fitting uncertainty.
 rng=np.random.default_rng(SEED);draws=rng.integers(0,len(worlds),(BOOTSTRAPS,len(worlds)));contrasts={}
 def pooled_from_worlds(method,indices):
  ms=[results[method]['per_world'][worlds[i]] for i in indices];tp=sum(m['tp'] for m in ms);fp=sum(m['fp'] for m in ms);fn=sum(m['fn'] for m in ms);den=2*tp+fp+fn;aps=[m['ap'] for m in ms if m['ap'] is not None];return (2*tp/den if den else 0.,float(np.mean(aps)) if aps else None)
 for name in results:
  if name=='direct__raw_0_5':continue
  for base in ['direct__raw_0_5','direct__train_threshold','direct__logistic_score_only']:
   differences=[];apdiff=[]
   for dr in draws:
    a=pooled_from_worlds(name,dr);b=pooled_from_worlds(base,dr);differences.append(a[0]-b[0]);
    if a[1] is not None and b[1] is not None:apdiff.append(a[1]-b[1])
   contrasts[name+' minus '+base]={'f1_difference':results[name]['f1']-results[base]['f1'],'f1_world_bootstrap_95_interval':np.quantile(differences,[.025,.975]).tolist(),'macro_world_ap_difference':results[name]['macro_world_ap']-results[base]['macro_world_ap'],'macro_world_ap_bootstrap_95_interval':np.quantile(apdiff,[.025,.975]).tolist()}
 report={'title':'Historical V8 relationship learning: strict nested world-heldout diagnostic','status':'post_hoc_historical_development_only','configured_auditor':'gpt-6.1-sol/high','sklearn_version':sklearn.__version__,'worlds':worldrecords,'independent_worlds':24,'relation_rows':len(rows),'positive_pairs':int(sum(y)),'negative_pairs':int(len(y)-sum(y)),'endpoint':'Synthetic pre-language acquaintance truth (binary), NOT fine relation types, public identifiability, profile accuracy or a20profilepointresult.','fixed_policy':policy,'results':results,'paired_descriptive_cluster_bootstrap':{'replicates':BOOTSTRAPS,'seed':SEED,'contrasts':contrasts,'scope':'Resample24whole worlds with replacement using alreadyheldoutOOF predictions. Descriptive intervals conditional on fitting; overlapping training sets and posthoc model comparisons preclude confirmatory significance.'},'private_artifacts':{'inputs':str(PRIVATE/'input_rows.private.json'),'oof_predictions':str(PRIVATE/'oof_predictions.private.json'),'weights_folds':str(PRIVATE/'outer_fold_models.private.json'),'boost_models_directory':str(PRIVATE/'models')},'limitations':['AllV8worlds were previously exposed; LOOW does not make them freshV9confirmation.','Sourceauthor and taskmodels share family; language/graph generation may introduce synthetic shortcuts.','Hyperparameters and threshold chosen solely inside outertrainingworlds. The diagnostic family itself is posthoc and multiple comparisons unadjusted.','Source/world/actorIDs are joiningkeys only; none is a predictor feature. Complete acquired world archives enter feature extraction, so this testscommonarchive relationshipclassification and notonlinediscovery.','Binary relationshiptruth can be unobservable from publiclanguage. Labels do not establish that a missing tie is a recoverable public inference error.','Boosted/logistic comparisons are finite mechanism diagnostics, not a proposed novel algorithm or profile20pointclaim.','The17methods and8640+predictions are correlated:24independent worlds, notrows ormethods asreplicates.'],'input_sha256':HASHES,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'elapsed_seconds':time.time()-start}
 for key,p in report['private_artifacts'].items():
  if Path(p).is_file():report.setdefault('artifact_sha256',{})[p]=hashlib.sha256(Path(p).read_bytes()).hexdigest()
 dump(REPORT,report);print(json.dumps({'report':str(REPORT),'elapsed_seconds':time.time()-start}),flush=True)
if __name__=='__main__':main()
