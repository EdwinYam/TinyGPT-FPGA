import sys,csv,re,statistics
from pathlib import Path
from analyze import analyze,shapes
home=Path(__file__).resolve().parent
allrows=[]
resources=[]
summary=[]
baseline={}
for n,arg in zip([1,2,4],sys.argv[1:],strict=True):
    path=Path(arg)
    analyze(path,n)
    assert 'CYCLE,0,4f6e6365,191667' in (path/'verify.log').read_text()
    fit=(path/'bench.fit.summary').read_text()
    def used(field):
        return int(re.search(re.escape(field)+r'\s*:\s*([\d,]+)',fit)[1].replace(',',''))
    sta=(path/'bench.sta.summary').read_text()
    def slack(kind):
        return min(map(float,re.findall('Type  : .*? Model '+kind+r' .*?\nSlack : ([\d.\-]+)',sta)))
    resources.append([n,path.name,used('Logic utilization (in ALMs)'),used('Total DSP Blocks'),used('Total RAM Blocks'),used('Total registers'),slack('Setup'),slack('Hold')])
    with (path/'metrics.csv').open() as f: data=list(csv.DictReader(f))
    allrows.extend(data)
    for m,k in shapes:
        rows=[r for r in data if int(r['M'])==m and int(r['K'])==k]
        assert len(rows)==5
        def med(key): return statistics.median(float(r[key]) for r in rows)
        if n==1: baseline[m,k]=med('MMAC_s')
        summary.append([n,m,k,*[med(key) for key in ('cycles','active','startup','stall','drain','MB_s','MMAC_s','util_pct','steady_pct')],med('MMAC_s')/baseline[m,k],max(int(r['cycles']) for r in rows)-min(int(r['cycles']) for r in rows)])
for file,header,rows in [('resources','tokens,run,ALM,DSP,M10K,registers,setup_ns,hold_ns',resources),('summary','tokens,M,K,cycles,active,startup,stall,drain,MB_s,MMAC_s,util_pct,steady_pct,speedup,spread',summary)]:
    with (home/(file+'.csv')).open('w',newline='') as f:
        csv.writer(f).writerows([header.split(',')]+rows)
with (home/'trials.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=allrows[0].keys())
    writer.writeheader()
    writer.writerows(allrows)
print({key:sum(int(r[key]) for r in allrows) for key in ('checked_outputs','saturated','ties')})
