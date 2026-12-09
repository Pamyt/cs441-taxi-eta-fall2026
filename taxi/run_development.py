"""Train on Jan-Apr 2025, validate on May; leave the June test set unopened."""
import hashlib,json,os,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parent
RAW=ROOT/'data/raw';RAW.mkdir(parents=True,exist_ok=True)
OUT=ROOT/'development';OUT.mkdir(exist_ok=True)
SOURCE='https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page'
URLS={f'yellow_tripdata_2025-{m:02d}.parquet':f'https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-{m:02d}.parquet' for m in range(1,6)}
URLS['taxi_zone_lookup.csv']='https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv'
FEATURES=['PULocationID','DOLocationID','hour','weekday','month']
COLS=['tpep_pickup_datetime','tpep_dropoff_datetime','PULocationID','DOLocationID']
plan=dict(created_at=datetime.now(timezone.utc).isoformat(),source=SOURCE,source_urls=URLS,
 training_months=[1,2,3,4],validation_month=5,test_month=6,test_accessed=False,
 sample_per_month=25000,sampling='Uniform independent random priority among eligible rows, seed 44100+month; equal training sample per month',
 filters=['Both zones are Manhattan according to official zone lookup','Pickup timestamp is in the nominal 2025 month','Duration is finite and strictly positive, at most 180 minutes','All four source fields are present'],
 features=FEATURES,target='Dropoff timestamp minus pickup timestamp in minutes',
 excluded_features=['actual trip distance','dropoff timestamp','fares','tips','payment','post-trip measurements'],
 models=['global median','route median with minimum five training examples and global fallback','ridge alpha=1 with one-hot features','histogram gradient boosting absolute-error loss, max_leaf_nodes in {15,31}, max_iter=250, learning_rate=0.1'],
 selection='Choose lowest May validation MAE; do not access June until the full configuration is frozen',
 caveats=['Recorded destination is used as a proxy for the planned destination known at query time','Extreme and invalid durations are excluded by a fixed rule','TLC does not guarantee data accuracy','Development validation metrics are not final test results'])
f=OUT/'plan.json'
if not f.exists():f.write_text(json.dumps(plan,indent=2)+'\n')

def download(pair):
 name,url=pair;p=RAW/name
 if not p.exists():
  temp=p.with_suffix(p.suffix+'.download')
  with urlopen(url,timeout=45) as response,temp.open('wb') as target:
   while True:
    b=response.read(1024*1024)
    if not b:break
    target.write(b)
  temp.replace(p)
 result=dict(name=name,url=url,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 print('SOURCE',name,result['bytes'],flush=True)
 return result

def sample_month(m,zones):
 p=RAW/f'yellow_tripdata_2025-{m:02d}.parquet'
 rng=np.random.default_rng(44100+m);chosen=None;stats=dict(month=m,raw=0,valid=0)
 for batch in pq.ParquetFile(p).iter_batches(batch_size=150000,columns=COLS):
  d=batch.to_pandas();stats['raw']+=len(d)
  d=d.dropna(subset=COLS)
  duration=(d.tpep_dropoff_datetime-d.tpep_pickup_datetime).dt.total_seconds()/60
  valid=d.PULocationID.isin(zones)&d.DOLocationID.isin(zones)&d.tpep_pickup_datetime.dt.year.eq(2025)&d.tpep_pickup_datetime.dt.month.eq(m)&duration.gt(0)&duration.le(180)&np.isfinite(duration)
  d=d.loc[valid].copy();d['duration_minutes']=duration.loc[valid];stats['valid']+=len(d)
  d['priority']=rng.random(len(d))
  chosen=pd.concat([chosen,d],ignore_index=True) if chosen is not None else d
  chosen=chosen.nsmallest(25000,'priority')
 chosen=chosen.sort_values('tpep_pickup_datetime').reset_index(drop=True)
 chosen['hour']=chosen.tpep_pickup_datetime.dt.hour
 chosen['weekday']=chosen.tpep_pickup_datetime.dt.dayofweek
 chosen['month']=m
 for col in FEATURES:chosen[col]=chosen[col].astype('int64')
 chosen=chosen.drop(columns=['priority'])
 assert len(chosen)==25000
 chosen.to_parquet(OUT/f'sample_2025_{m:02d}.parquet',index=False)
 stats['sample']=len(chosen);print('SAMPLE',json.dumps(stats),flush=True)
 return chosen,stats

def score(y,pred,hours):
 pred=np.maximum(np.asarray(pred),0);error=np.abs(y-pred)
 peak=hours.isin([7,8,9,16,17,18,19]).to_numpy()
 return dict(mae_minutes=float(error.mean()),p90_absolute_error_minutes=float(np.quantile(error,.9)),peak_mae_minutes=float(error[peak].mean()),offpeak_mae_minutes=float(error[~peak].mean()),n=len(y))

def main():
 with ThreadPoolExecutor(max_workers=3) as pool:manifest=list(pool.map(download,URLS.items()))
 (OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 zones=pd.read_csv(RAW/'taxi_zone_lookup.csv');manhattan=set(zones.loc[zones.Borough.eq('Manhattan'),'LocationID'].astype(int))
 rows=[];audit=[]
 for m in range(1,6):
  d,a=sample_month(m,manhattan);rows.append(d);audit.append(a)
 train=pd.concat(rows[:4],ignore_index=True);valid=rows[4]
 assert train.month.le(4).all() and valid.month.eq(5).all()
 x,y=train[FEATURES],train.duration_minutes.to_numpy();v,z=valid[FEATURES],valid.duration_minutes.to_numpy()
 global_median=float(np.median(y));predictions={'global_median':np.full(len(z),global_median)}
 route=train.groupby(['PULocationID','DOLocationID']).duration_minutes.agg(['median','count'])
 route['median']=route['median'].where(route['count']>=5)
 predictions['route_median']=valid[['PULocationID','DOLocationID']].join(route['median'],on=['PULocationID','DOLocationID'])['median'].fillna(global_median).to_numpy()
 results={n:score(z,p,valid.hour) for n,p in predictions.items()}
 models={'ridge':make_pipeline(OneHotEncoder(handle_unknown='ignore'),Ridge(alpha=1,solver='lsqr'))}
 for leaves in [15,31]:
  models[f'boosting_leaves{leaves}']=HistGradientBoostingRegressor(loss='absolute_error',max_leaf_nodes=leaves,max_iter=250,learning_rate=.1,categorical_features=[True,True,False,False,False],early_stopping=False,random_state=441)
 with threadpool_limits(limits=2):
  for name,model in models.items():
   start=time.perf_counter();model.fit(x,y);pred=model.predict(v)
   predictions[name]=np.maximum(pred,0);results[name]=dict(**score(z,pred,valid.hour),training_seconds=time.perf_counter()-start)
   print('VALIDATION',name,json.dumps(results[name]),flush=True)
   (OUT/'metrics.json').write_text(json.dumps(results,indent=2)+'\n')
 chosen=min(models,key=lambda k:results[k]['mae_minutes'])
 record=dict(completed_at=datetime.now(timezone.utc).isoformat(),training_n=len(train),validation_n=len(valid),selected_model=chosen,selection_data='May 2025 validation only',test_accessed=False,feature_columns=FEATURES,source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),filters_by_month=audit,metrics=results)
 (OUT/'development_summary.json').write_text(json.dumps(record,indent=2)+'\n')
 table=valid[['tpep_pickup_datetime',*FEATURES,'duration_minutes']].copy()
 for name,pred in predictions.items():table[name]=pred
 table.to_parquet(OUT/'validation_predictions.parquet',index=False)
 print('COMPLETE',json.dumps(record),flush=True)
if __name__=='__main__':main()
