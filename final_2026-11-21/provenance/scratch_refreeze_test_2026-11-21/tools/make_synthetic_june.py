"""SYNTHETIC test input: May 2025 development trips shifted by 31 days. No June data are involved."""
import sys
runtime, source, target = sys.argv[1:4]
sys.path.insert(0, runtime)
import pandas as pd
import pyarrow.parquet as pq
columns = ['tpep_pickup_datetime', 'tpep_dropoff_datetime', 'PULocationID', 'DOLocationID']
frame = pq.read_table(source, columns=columns).to_pandas()
for column in columns[:2]:
    frame[column] = frame[column] + pd.Timedelta(days=31)
frame.to_parquet(target, index=False)
print('rows', len(frame), 'pickup range', frame[columns[0]].min(), frame[columns[0]].max())
