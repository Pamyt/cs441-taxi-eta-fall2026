"""Build the taxi report and figures from saved local contrasts."""
from pathlib import Path
import sys,json,hashlib,collections
from xml.sax.saxutils import escape
TAXI=Path(__file__).resolve().parent
CON=TAXI/'contrasts_2026-10-25'
sys.path[:0]=[str(TAXI),str(TAXI/'.runtime')]
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image,KeepTogether
from pypdf import PdfReader
from report_style import register_fonts,FONT,BOLD
register_fonts()
S={
 'body':ParagraphStyle('Body',fontName=FONT,fontSize=10,leading=12,spaceAfter=6),
 'head':ParagraphStyle('Head',fontName=BOLD,fontSize=12,leading=14.4,spaceBefore=7,spaceAfter=5),
 'title':ParagraphStyle('Title',fontName=BOLD,fontSize=14.4,leading=17.3,spaceAfter=8),
 'small':ParagraphStyle('Small',fontName=FONT,fontSize=9,leading=10.8,spaceAfter=4),
 'cell':ParagraphStyle('Cell',fontName=FONT,fontSize=9,leading=10.8,spaceAfter=0),
 'boldcell':ParagraphStyle('BoldCell',fontName=BOLD,fontSize=9,leading=10.8,spaceAfter=0),
}
def p(t,style='body'):return Paragraph(t,S[style])
def table(rows,widths):
 t=Table([[p(escape(str(v)),'boldcell' if i==0 else 'cell') for v in row] for i,row in enumerate(rows)],colWidths=widths,hAlign='LEFT',repeatRows=1)
 t.setStyle(TableStyle([('LINEABOVE',(0,0),(-1,0),.8,colors.black),('LINEBELOW',(0,0),(-1,0),.5,colors.black),('LINEBELOW',(0,-1),(-1,-1),.8,colors.black),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]));return t
def build(path,e,title,expected):
 path.parent.mkdir(exist_ok=True,parents=True)
 def footer(c,d):
  c.setFont(FONT,8.5);c.drawString(54,30,'October 25, 2026');c.drawRightString(558,30,str(d.page))
 doc=SimpleDocTemplate(str(path),pagesize=(612,792),leftMargin=54,rightMargin=54,topMargin=43,bottomMargin=44,title=title,author='Jinwu Hu')
 doc.build(e,onFirstPage=footer,onLaterPages=footer)
 reader=PdfReader(path);assert len(reader.pages)==expected,(path,len(reader.pages),expected)
 path.with_suffix('.txt').write_text('\n\n'.join(page.extract_text() for page in reader.pages)+'\n')
 return {'path':str(path),'pages':expected,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
def heading(t,meta):return [p(t,'title'),p('Jinwu Hu (jinwuhu2) | October 25, 2026 | '+meta,'small')]
def main():
 t=json.loads((CON/'summary.json').read_text())
 assert json.loads((CON/'verification.json').read_text())['all_checks_passed']
 m=t['metrics']
 plt.rcParams.update({'font.family':'DejaVu Serif','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':180})
 # Standalone scientific figures use recorded values only.
 fig,ax=plt.subplots(1,2,figsize=(7,2.5),layout='constrained')
 ab=['boosting_leaves31','no_month','zones_only','no_origin','no_destination'];labels=['Full','No month','Zones only','No origin','No destination']
 bars=ax[0].barh(labels,[m[n]['mae_minutes'] for n in ab],color=['#183f57']+['#79939f']*4);ax[0].invert_yaxis();ax[0].set_xlabel('May MAE (minutes)');ax[0].set_xlim(0,7.2)
 for bar,n in zip(bars,ab):ax[0].text(bar.get_width()+.08,bar.get_y()+bar.get_height()/2,f'{m[n]["mae_minutes"]:.2f}',va='center',fontsize=8)
 lc=t['learning_curve'];xx=[v['training_n']/1000 for v in lc];yy=[v['mean_mae'] for v in lc]
 ax[1].plot(xx,yy,'o-',color='#183f57');ax[1].errorbar(xx[:2],yy[:2],yerr=[[v['mean_mae']-v['min_mae'] for v in lc[:2]],[v['max_mae']-v['mean_mae'] for v in lc[:2]]],fmt='none',color='#183f57',capsize=4)
 ax[1].set_xlabel('Training examples (thousands)');ax[1].set_ylabel('May MAE (minutes)');ax[1].set_xticks(xx);ax[1].grid(axis='y',alpha=.2)
 fig.savefig(CON/'ablation_learning_curve.png');plt.close(fig)
 gm=pd.read_csv(CON/'group_metrics.csv');hours=gm[gm.dimension.eq('hour')].copy();hours['hour']=hours.group.astype(int)
 fig,ax=plt.subplots(figsize=(7,2.5),layout='constrained')
 for name,label,col in [('route_median','Route median','#aaaaaa'),('route_block_weekend_median','Route + time + weekend','#be7c43'),('boosting_leaves31','Gradient boosting','#183f57')]:
  rows=hours[hours.model.eq(name)].sort_values('hour');ax.plot(rows.hour,rows.mae_minutes,label=label,color=col,marker='o',markersize=2.5)
 ax.set_xlabel('Pickup hour');ax.set_ylabel('May MAE (minutes)');ax.set_xticks(range(0,24,3));ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,fontsize=8)
 fig.savefig(CON/'hourly_error.png');plt.close(fig)
 # Taxi: all planned contrasts, including negative and sparse-group results.
 e=heading('Pre-Trip Taxi Travel Time Estimation in Manhattan','Local development contrasts')
 e += [p('Question and controlled data split','head'),p('Does the model still improve on a time-aware route baseline, and which inputs explain its validation performance? The fixed data contain 100,000 January-April 2025 training trips (25,000 per month) and 25,000 May validation trips from NYC TLC [1]. June remains unopened. This follow-up reuses the exact saved samples and checks their hashes; no additional data were downloaded.'),p('Eligibility requires both zones in Manhattan, a pickup timestamp within its source month, all required fields, and duration in (0,180] minutes. Inputs are pickup zone, planned destination zone, departure hour, weekday and month. Recorded destination is a proxy for a destination known before departure. Dropoff time defines the target only; actual distance, fares, tips and other trip outcomes are excluded.'),p('Stronger simple baselines','head'),p('Route median requires at least five training trips and otherwise uses the global median. Route + hour first requires five trips in the route-hour cell. Route + block + weekend first requires ten trips in the route/three-hour-block/weekend cell, then backs off to route/block with ten trips, route with five, and finally global median. All medians and support counts use training data only. These thresholds were written into the contrast plan before the run.')]
 rows=[['Method','MAE (min)','90th abs. error','Peak MAE','Off-peak MAE']]
 for n,label in [('global_median','Global median'),('route_median','Route median'),('route_hour_median','Route + hour'),('route_block_weekend_median','Route + block + weekend'),('ridge','Ridge'),('boosting_leaves15','Boosting, 15 leaves'),('boosting_leaves31','Boosting, 31 leaves')]:rows.append([label]+[f'{m[n][k]:.3f}' for k in ['mae_minutes','p90_absolute_error_minutes','peak_mae_minutes','offpeak_mae_minutes']])
 e += [table(rows,[165,72,104,80,83]),Spacer(1,6),p('Peak means hours 07:00-09:59 or 16:00-19:59, including weekends. Metrics are on the same May validation trips; smaller is better.','small'),p('Main finding','head'),p('The existing 31-leaf model has MAE 3.648 minutes, compared with 4.303 for the strongest new simple baseline: a 0.656-minute or 15.2% reduction. Its paired date-bootstrap interval for the MAE difference is [-0.697, -0.611] minutes. This is exploratory uncertainty on development data, not an independent final-test result.'),p('The strongest baseline reaches its most specific route/block/weekend cell for 8,826/25,000 trips (35.3%), falls back to route/block for 4,174, to route for 11,100, and to the global median for 900. Sparse support limits simple lookup tables; the result should not be attributed entirely to the choice of learning algorithm.'),PageBreak()]
 e += [p('Feature controls and training-size sensitivity','title'),p('Fixed estimator settings','head'),p('Every new learned-model fit uses scikit-learn 1.7.2 histogram gradient boosting [2], absolute-error loss, 31 leaves, 250 iterations, learning rate 0.1, no early stopping and random state 441. Zone IDs remain categorical; time fields are numeric. The complete five-feature model reproduces every original prediction exactly. All new fits ran locally on Apple M3 with two numerical threads.'),table([['Features retained','May MAE','Change from full']]+[[label,f'{m[n]["mae_minutes"]:.3f}',f'{m[n]["mae_minutes"]-m["boosting_leaves31"]["mae_minutes"]:+.3f}'] for n,label in [('boosting_leaves31','All five inputs'),('no_month','All except month'),('zones_only','Pickup and destination zones only'),('no_origin','Destination and time only'),('no_destination','Pickup and time only')]],[286,109,109]),Spacer(1,6),p('Removing either endpoint substantially worsens MAE. Keeping both zones but removing time raises MAE from 3.648 to 4.104; time contributes useful conditional information. Month adds a smaller 0.066-minute improvement on May. These are retrained-model comparisons, not causal feature effects or guarantees about future months.'),p('Nested training subsets','head'),p('For each seed 441, 442 and 443, a random permutation within each training month creates nested 25,000- and 50,000-row samples, balanced across months. The 100,000-row point uses the complete training set once. May validation rows never enter training.'),table([['Training rows','Runs','Mean May MAE','Observed min-max']]+[[str(v['training_n']),str(v['runs']),f'{v["mean_mae"]:.3f}',f'{v["min_mae"]:.3f}-{v["max_mae"]:.3f}'] for v in lc],[126,55,139,184]),Spacer(1,7),Image(str(CON/'ablation_learning_curve.png'),width=504,height=180),p('Error bars show the minimum and maximum over three training subsamples, not confidence intervals. The 100,000-row point has no replicate spread. More training data improves this fixed configuration across the tested range; further gains are not established.','small'),PageBreak()]
 e += [p('Where errors remain','title'),Image(str(CON/'hourly_error.png'),width=504,height=180),p('All 24 hourly strata use the same May validation sample. Small strata have noisier estimates; no model was selected separately by hour. Exact counts and errors by hour, weekday and route support are saved in group_metrics.csv.','small'),p('Route support','head')]
 rows=[['Training observations on route','Validation n','Route median MAE','Time baseline MAE','Model MAE']]
 for label in ['20+','5-19','1-4','unseen']:
  z=gm[gm.dimension.eq('route_support')&gm.group.astype(str).eq(label)]
  if len(z):
   z=z.set_index('model');rows.append([label,str(int(z.iloc[0]['n'])),*[f'{z.loc[n,"mae_minutes"]:.3f}' for n in ['route_median','route_block_weekend_median','boosting_leaves31']]])
 e += [table(rows,[153,66,94,99,92]),Spacer(1,6),p('Uncertainty and limitations','head'),p('The 95% paired intervals resample the 31 May pickup dates with replacement for 10,000 draws (seed 4411025), recomputing the difference in weighted mean absolute error. Grouping by date accounts for dependence within a date, but does not model serial dependence across dates. Intervals are descriptive, with no multiple-comparison adjustment, and do not correct for prior model selection on May.'),p('The filtered population excludes trips longer than 180 minutes and non-Manhattan routes. TLC records may contain provider errors [1]. The recorded destination is retrospective and may differ from a destination intended at departure. One validation month and sample-size contrasts do not establish seasonal stability or out-of-city generalization. The observed May improvement is retained as development evidence; June stays untouched until the complete final method is frozen.'),p('Reproduction and next step','head'),p('run_development.py reconstructs the original chronological samples. contrasts_2026-10-25/run_contrasts.py reproduces the fixed contrasts from those local samples. The package includes source hashes, the pre-run plan, training-subset row IDs, all validation predictions and checks. The original development logs remain unchanged. The next step is to freeze the final specification and perform the reserved June evaluation, then report both improvements and failures.'),p('References','head'),p('[1] NYC Taxi and Limousine Commission. <link href="https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page">TLC Trip Record Data</link>. 2025 yellow-taxi files and zone lookup; accessed October 25, 2026.<br/>[2] scikit-learn 1.7.2. <link href="https://scikit-learn.org/1.7/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html">HistGradientBoostingRegressor documentation</link>. Absolute-error loss and categorical-feature support.','small')]
 taxi_artifact=build(TAXI/'CS441_Taxi_Development_Report.pdf',e,'CS441 Taxi Development Contrasts',3)
 print(json.dumps(taxi_artifact,indent=2))
if __name__=='__main__':main()
