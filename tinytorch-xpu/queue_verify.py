"""Offline audit of raw captures. No NumPy, Quartus or board required."""
from pathlib import Path
import csv,json
from statistics import median

root=Path(__file__).parent/'data'
dest=root/'v03'
def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))

def check(ok,msg):
    if not ok:
        raise ValueError(msg)

def main():
    data=json.loads((dest/'outputs.json').read_text())
    check(data['cpu']==data['xpu'] and len(data['xpu'])==65,'raw comparison')
    baseline=read(root/'v02/metrics.csv')
    rows=read(dest/'metrics.csv')
    device=[r for r in rows if r['device']=='xpu']
    cpu=[r for r in rows if r['device']=='cpu']
    check(len(device)==len(cpu)==65,'cases')
    matched=read(dest/'baseline.csv') if (dest/'baseline.csv').exists() else []
    if matched:
        check(json.loads((dest/'baseline.json').read_text())==data['cpu'],'matched v02 outputs')
        check(len(matched)==65,'v02 cases')
        for a,b in zip(matched,device):
            check(all(a[k]==b[k] for k in ('case','repeat','batch','mode','cycles')),'v02 workload')
    count=0
    for i,(c,x,y) in enumerate(zip(cpu,device,data['xpu'])):
        check(all(c[key]==x[key] for key in ('trial','case','mode','repeat','batch')),'case order')
        n=int(x['repeat'])*int(x['batch'])
        train=x['mode']=='train'
        check(int(x['cycles'])==n*(294 if train else 42),'lost execution')
        check(int(x['ticks'])>=int(x['cycles']) and int(x['polls'])>=1,'no fence')
        values=sum(map(len,y.values()))
        check(values==(57 if train else 8),'incomplete result')
        count+=values
    for r in read(root/'v02/outputs.csv'):
        if r['case']=='first':
            check(list(map(int,r['raw'].split()))==data['xpu'][0][r['name']],'v0.2 mismatch')
    print('PASS',count,'values per backend')
    print('cold us',device[0]['wall_us'],'setup us',device[0]['setup_us'])
    for mode,case in [('train','resident'),('infer','inference')]:
        base=median(float(r['wall_ms'])*1000 for r in baseline if r['device']=='xpu' and r['case']==case)
        print(mode,'v02 us',base)
        for scenario,n in [('single',1),('loop',100),('loop',1000),('ring',1),('async',1)]:
            def group(records):
                return [r for r in records if r['mode']==mode and r['case']==scenario and int(r['repeat'])==n]
            g=group(device)
            check(len(g)=={'single':20,'loop':5}.get(scenario,1),'trial count')
            def mid(k,records=g):
                return median(float(r[k]) for r in records)
            us=mid('per_graph_us')
            if matched:
                old=mid('per_graph_us',group(matched))
                print('matched v02',round(old,4),'ratio',round(old/us,2))
            print(scenario,n,'us/graph',round(us,4),'ratio',round(base/us,2),
                  'cpu',round(mid('per_graph_us',group(cpu)),4),'submit',round(mid('submit_us'),2),
                  'collect',round(mid('collect_us'),2),'polls',mid('polls'))
    dma=read(dest/'dma.csv')
    check(len(dma)==18,'DMA cases')
    for row in dma:
        check(int(row['ticks'])==2*int(row['words'])+1,'DMA timing')
    print('8192-byte local DMA MB/s',median(float(r['local_MB_s']) for r in dma if r['words']=='4096'))
    print('8192-byte JTAG roundtrip incl clear us',median(float(r['roundtrip_with_clear_us']) for r in dma if r['words']=='4096'))
if __name__=='__main__':
    main()
