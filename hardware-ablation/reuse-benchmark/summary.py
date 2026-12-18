"""Summarize validated hardware runs, including per-fit resources."""
import sys,re,csv,statistics
from pathlib import Path
from analyze import analyze
home=Path(__file__).resolve().parent
rows=[]
for n,path in zip([1,2,4],sys.argv[1:],strict=True):
    out=Path(path)
    analyze(out,n)
    with (out/'metrics.csv').open() as f: data=list(csv.DictReader(f))
    fit=(out/'bench.fit.summary').read_text()
    def used(label):
        return int(re.search(re.escape(label)+r'\s*:\s*([0-9,]+)',fit)[1].replace(',',''))
    sta=(out/'bench.sta.summary').read_text()
    def slack(kind):
        return min(map(float,re.findall('Type  : .*? Model '+kind+r' .*?\nSlack : ([\d.\-]+)',sta)))
    assert 'CYCLE,0,4f6e6365,191667' in (out/'verify.log').read_text()
    def med(key): return statistics.median(float(r[key]) for r in data)
    if n==1: ref=med('MMAC_s')
    rows.append([n,out.name,med('cycles'),med('stall'),med('startup'),med('MB_s'),med('MMAC_s'),med('MMAC_s')/ref,med('util_pct'),used('Logic utilization (in ALMs)'),used('Total DSP Blocks'),used('Total RAM Blocks'),used('Total registers'),slack('Setup'),slack('Hold')])
    print(rows[-1])
    (home/f'4x{n}.csv').write_bytes((out/'metrics.csv').read_bytes())
with (home/'summary.csv').open('w',newline='') as f:
    csv.writer(f).writerows([['tokens','run','cycles','stall','startup','MB_s','MMAC_s','speedup','util_pct','ALM','DSP','M10K','registers','setup_ns','hold_ns']]+rows)
