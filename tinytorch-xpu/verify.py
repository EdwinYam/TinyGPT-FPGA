"""Validate archived CPU and FPGA rows without a compiler, cable or NumPy."""
import csv
from pathlib import Path
from statistics import median

root=Path(__file__).resolve().parent
def read(path):
    with path.open(encoding="utf-8-sig") as stream:return list(csv.DictReader(stream))
def check(ok,msg):
    if not ok:raise ValueError(msg)

def verify():
    rows=read(root/'data/outputs.csv')
    timing=read(root/'data/metrics.csv')
    gold=[int(r['raw']) for r in read(root.parent/'xpu0/runtime/data/train.csv')]
    check(len(gold)==56 and len(rows)==342 and len(timing)==18,'truncated archive')
    group=[('z',8),('y',8),('dz',8),('dw',6),('dx',12),('weight',6),('pred',8),('loss',1)]
    metrics={}
    for device in ('cpu','xpu'):
        for run in range(3):
            pick=lambda x:[r for r in x if r['device']==device and int(r['run'])==run]
            sample=pick(rows)
            check([(r['name'],int(r['index'])) for r in sample]==
                  [(name,i) for name,n in group for i in range(n)],'tensor layout')
            check([int(r['raw']) for r in sample]==gold+[151],'numerical mismatch')
            steps=pick(timing)
            check([s['stage'] for s in steps]==['backward','sgd','forward'],'missing stage')
            for s in steps:
                key=(run,s['stage'])
                counts=tuple(int(s[k]) for k in ('commands','macs','vector'))
                if device=='cpu':metrics[key]=counts
                else:
                    check(metrics[key]==counts,'work mismatch')
                    check(int(s['cycles'])>0 and abs(int(s['cycles'])-50*float(s['core_us']))<1e-8,'invalid core time')
        for stage in ('backward','sgd','forward'):
            subset=[r for r in timing if r['device']==device and r['stage']==stage]
            print(device,stage,{k:round(median(float(r[k]) for r in subset),4)
                for k in ('runtime_us','wall_ms','cycles')})
        totals=[float(r['total_wall_ms']) for r in timing if r['device']==device and r['stage']=='backward']
        print(device,'median end-to-end ms',round(median(totals),4))
    print('PASS 171 paired values and 18 stage profiles')

if __name__=='__main__':verify()

