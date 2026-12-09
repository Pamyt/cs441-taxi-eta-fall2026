"""Local, prespecified development contrasts; never access the June test set."""
import hashlib,json,os,platform,sys,time
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'.runtime'))
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits
import sklearn
OUT=Path(__file__).resolve().parent
DEV=ROOT/'development'
FEATURES=['PULocationID','DOLocationID','hour','weekday','month']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,x):(OUT/name).write_text(json.dumps(x,indent=2)+'\n')
def score(y,p,h):
 e=np.abs(y-p);peak=np.isin(h,[7,8,9,16,17,18,19])
 return {'n':len(y),'mae_minutes':float(e.mean()),'p90_absolute_error_minutes':float(np.quantile(e,.9)), 'peak_mae_minutes':float(e[peak].mean()),'offpeak_mae_minutes':float(e[~peak].mean())}
def main():
 assert not (OUT/'completed.json').exists(),'Completed run is immutable; use a new directory.'
 inputs=[DEV/f'sample_2025_{i:02d}.parquet' for i in range(1,6)]+[DEV/'validation_predictions.parquet']
 source_hashes={str(p.relative_to(ROOT)):sha(p) for p in inputs}
 plan={'created_utc':datetime.now(timezone.utc).isoformat(),'execution':'Local CPU, two numerical threads; no downloads or model services.','training_months':[1,2,3,4],'validation_month':5,'test_month':6,'test_accessed':False,'input_sha256':source_hashes,'source_sha256':sha(Path(__file__)),
 'baseline_plan':['Route x hour median with >=5 training observations; route median (>=5) then global fallback.','Route x 3-hour block x weekend median with >=10 observations; route x 3-hour block (>=10), route (>=5), then global fallback.'],
 'ablation_plan':{'zones_only':['PULocationID','DOLocationID'],'no_destination':['PULocationID','hour','weekday','month'],'no_origin':['DOLocationID','hour','weekday','month'],'no_month':['PULocationID','DOLocationID','hour','weekday']},
 'model_configuration':{'loss':'absolute_error','max_leaf_nodes':31,'max_iter':250,'learning_rate':.1,'early_stopping':False,'random_state':441},
 'size_plan':{'rows':[25000,50000,100000],'subsample_seeds':[441,442,443],'sampling':'Nested random permutations separately within each training month, equal allocation per month; 100k uses the complete fixed training sample once.'},
 'uncertainty':'Exploratory paired bootstrap over the 31 May pickup dates; resample dates with replacement, aggregate absolute-error sums and counts; 10000 draws, seed 4411025. No claim of independent final-test significance or adjustment for development selection.',
 'group_analysis':['departure hour','weekday','route seen >=20, 5-19, 1-4 or 0 training observations'],
 'selection':'Report every planned contrast. Existing 100k full model is the fixed anchor; no final test is selected or opened.'}
 save('plan.json',plan)
 train=pd.concat([pd.read_parquet(p) for p in inputs[:4]],ignore_index=True)
 valid=pd.read_parquet(inputs[4]);old=pd.read_parquet(inputs[5])
 assert len(train)==100000 and len(valid)==25000
 assert set(train['month'])=={1,2,3,4} and set(valid['month'])=={5}
 assert old['tpep_pickup_datetime'].equals(valid['tpep_pickup_datetime'])
 assert np.array_equal(old['duration_minutes'],valid['duration_minutes'])
 for frame in [train,valid]:
  frame['hour_block']=frame['hour']//3;frame['weekend']=(frame['weekday']>=5).astype(int)
 y=valid['duration_minutes'].to_numpy();h=valid['hour'].to_numpy();global_med=float(train['duration_minutes'].median())
 pred={n:old[n].to_numpy().copy() for n in ['global_median','route_median','ridge','boosting_leaves15','boosting_leaves31']}
 baseline_coverage={};runs={}
 def hierarchical(name,levels):
  values=np.full(len(valid),np.nan);assigned=np.full(len(valid),'global',dtype=object);support=np.zeros(len(valid),int)
  for label,keys,minimum in levels:
   stats=train.groupby(keys)['duration_minutes'].agg(['median','count']).reset_index()
   match=valid[keys].merge(stats,on=keys,how='left',sort=False,validate='many_to_one')
   take=np.isnan(values)&(match['count'].fillna(0).to_numpy()>=minimum)
   values[take]=match.loc[take,'median'];assigned[take]=label;support[take]=match.loc[take,'count']
  values[np.isnan(values)]=global_med;pred[name]=values
  baseline_coverage[name]={str(k):int(v) for k,v in pd.Series(assigned).value_counts().items()}
  return assigned,support
 routekeys=['PULocationID','DOLocationID']
 a1,s1=hierarchical('route_hour_median',[('route_hour',routekeys+['hour'],5),('route',routekeys,5)])
 a2,s2=hierarchical('route_block_weekend_median',[('route_block_weekend',routekeys+['hour_block','weekend'],10),('route_block',routekeys+['hour_block'],10),('route',routekeys,5)])
 def fit(name,frame,features):
  model=HistGradientBoostingRegressor(**plan['model_configuration'],categorical_features=[f in routekeys for f in features])
  start=time.perf_counter();model.fit(frame[features],frame['duration_minutes']);seconds=time.perf_counter()-start
  pred[name]=np.maximum(model.predict(valid[features]),0)
  runs[name]={'training_n':len(frame),'features':features,'training_seconds':seconds,'metrics':score(y,pred[name],h)}
  print(name,json.dumps(runs[name]),flush=True);save('runs.json',runs)
 with threadpool_limits(limits=2):
  fit('full_reproduction',train,FEATURES)
  delta=float(np.max(np.abs(pred['full_reproduction']-pred['boosting_leaves31'])))
  assert delta<1e-9,('Original model predictions changed',delta)
  for name,features in plan['ablation_plan'].items():fit(name,train,features)
  sample_ids=[]
  for seed in plan['size_plan']['subsample_seeds']:
   rng=np.random.default_rng(seed);orders={m:rng.permutation(train.index[train.month.eq(m)].to_numpy()) for m in range(1,5)}
   for size in [25000,50000]:
    ids=np.concatenate([orders[m][:size//4] for m in range(1,5)])
    frame=train.loc[ids];name=f'size_{size}_seed{seed}'
    sample_ids.append({'model':name,'training_row_ids':ids.tolist()});fit(name,frame,FEATURES)
  save('training_subsets.json',sample_ids)
 metrics={name:score(y,p,h) for name,p in pred.items()}
 table=valid[['tpep_pickup_datetime',*FEATURES,'duration_minutes']].copy()
 for name,p in pred.items():table[name]=p
 table['route_hour_level']=a1;table['route_hour_support']=s1
 table['route_block_level']=a2;table['route_block_support']=s2
 support=train.groupby(routekeys).size().rename('route_count')
 route_count=valid[routekeys].join(support,on=routekeys)['route_count'].fillna(0).to_numpy()
 table['training_route_count']=route_count
 table.to_parquet(OUT/'validation_predictions.parquet',index=False)
 dates=pd.to_datetime(valid.tpep_pickup_datetime).dt.date.astype(str).to_numpy();days=np.unique(dates)
 counts=np.array([(dates==d).sum() for d in days]);rng=np.random.default_rng(4411025);draws=rng.integers(0,len(days),size=(10000,len(days)))
 anchor=np.abs(y-pred['boosting_leaves31']);comparisons={}
 for other in ['route_median','route_hour_median','route_block_weekend_median',*plan['ablation_plan']]:
  diff=anchor-np.abs(y-pred[other]);sums=np.array([diff[dates==d].sum() for d in days]);boot=sums[draws].sum(axis=1)/counts[draws].sum(axis=1)
  comparisons[other]={'difference_full_minus_comparator_minutes':float(diff.mean()),'paired_day_bootstrap_95':np.quantile(boot,[.025,.975]).tolist(),'relative_mae_reduction_full':float(1-metrics['boosting_leaves31']['mae_minutes']/metrics[other]['mae_minutes'])}
 support_groups=np.select([route_count>=20,route_count>=5,route_count>=1],['20+','5-19','1-4'],default='unseen')
 groups=[]
 for dimension,labels in [('hour',h),('weekday',valid.weekday.to_numpy()),('route_support',support_groups)]:
  for label in np.unique(labels):
   mask=labels==label
   for name in ['route_median','route_hour_median','route_block_weekend_median','boosting_leaves31']:
    groups.append({'dimension':dimension,'group':str(label),'n':int(mask.sum()),'model':name,'mae_minutes':float(np.abs(y[mask]-pred[name][mask]).mean())})
 pd.DataFrame(groups).to_csv(OUT/'group_metrics.csv',index=False)
 sizes=[]
 for size in [25000,50000,100000]:
  vals=[metrics[f'size_{size}_seed{s}']['mae_minutes'] for s in [441,442,443]] if size<100000 else [metrics['boosting_leaves31']['mae_minutes']]
  sizes.append({'training_n':size,'runs':len(vals),'mean_mae':float(np.mean(vals)),'min_mae':float(min(vals)),'max_mae':float(max(vals)),'sd_across_subsamples':float(np.std(vals,ddof=1)) if len(vals)>1 else None})
 summary={'created_utc':datetime.now(timezone.utc).isoformat(),'training_n':len(train),'validation_n':len(valid),'test_accessed':False,'metrics':metrics,'baseline_coverage':baseline_coverage,'comparisons':comparisons,'learning_curve':sizes,'reproduction_max_abs_prediction_difference':delta,'local_training_seconds_total':sum(v['training_seconds'] for v in runs.values()),'environment':{'python':sys.version.split()[0],'platform':platform.platform(),'numpy':np.__version__,'pandas':pd.__version__,'sklearn':sklearn.__version__}}
 save('summary.json',summary)
 assert source_hashes=={str(p.relative_to(ROOT)):sha(p) for p in inputs}
 save('completed.json',{'completed_utc':datetime.now(timezone.utc).isoformat(),'original_inputs_unchanged':True,'test_accessed':False,'source_sha256':sha(Path(__file__))})
 print('COMPLETE',json.dumps(summary),flush=True)
if __name__=='__main__':main()
