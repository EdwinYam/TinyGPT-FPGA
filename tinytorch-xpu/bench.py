from pathlib import Path
from statistics import median
from time import perf_counter
import csv,sys
import numpy as np
from tinytorch import Tensor,nn,optim,profiles

root=Path(__file__).resolve().parent
def check(ok,msg):
    if not ok:raise ValueError(msg)
def sample(device):
    profiles.clear()
    model=nn.Sequential(nn.Linear(3,2,[[.5,-.25],[.25,.5],[-.125,.25]]),nn.ReLU()).to(device)
    w=model.parameters()[0]
    x=Tensor([[1,0,.5],[0,1,.5],[1,1,0],[-1,.5,1]],True,device)
    target=Tensor([[1,0],[0,1],[1,1],[0,.5]],device=device)
    optimizer=optim.SGD(model.parameters(),lr=.125)
    start=perf_counter()
    optimizer.zero_grad()
    z=model.layers[0](x)
    z.retain_grad()
    y=model.layers[1](z)
    loss=nn.HalfSquaredError()(y,target)
    loss.backward()
    before=w.raw()
    optimizer.step()
    after=model(x)
    after.raw()
    total=(perf_counter()-start)*1000
    check([p["stage"] for p in profiles]==["backward","sgd","forward"],"stage count")
    vals=dict(z=z.raw(),y=y.raw(),dz=z.grad.raw(),dw=w.grad.raw(),dx=x.grad.raw(),
              weight=w.raw(),pred=after.raw(),loss=loss.raw())
    # Capture the actual gradient node, not a host reconstruction.
    check(not np.array_equal(before,w.raw()),"unchanged weights")
    exact=[float(np.square(out.numpy()-target.numpy()).sum()/2) for out in (y,after)]
    return vals,list(profiles),total,exact

def save(name,rows):
    with (root/'data'/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)

def main():
    board='--board' in sys.argv
    (root/'data').mkdir(exist_ok=True)
    archive=list(csv.DictReader((root.parent/'xpu0/runtime/data/train.csv').open()))
    gold=[int(r['raw']) for r in archive]
    ref=None
    records=[];outputs=[]
    for device in (['cpu','xpu'] if board else ['cpu']):
        sample(device) if device=='cpu' else None
        for run in range(3):
            values,stats,ms,exact=sample(device)
            flat=[int(x) for a in values.values() for x in a.flat]
            if ref is None:ref=flat
            check(flat==ref,device+' vs CPU mismatch')
            check(flat[:-1]==gold and flat[-1]==151,'archive or loss mismatch')
            check(exact[1]<exact[0],'SGD')
            for r in stats:
                records.append(dict(run=run,total_wall_ms=ms,**r))
            for name,a in values.items():
                for i,v in enumerate(a.flat):
                    outputs.append(dict(device=device,run=run,name=name,index=i,raw=int(v)))
            print(device,run,round(ms,3),exact,[(p['stage'],p['cycles']) for p in stats],flush=True)
        for stage in ('backward','sgd','forward'):
            rows=[r for r in records if r['device']==device and r['stage']==stage]
            print(device,stage,[median(r[k] for r in rows) for k in ('runtime_us','cycles','wall_ms')],flush=True)
    if board:
        for c,b in zip(records[:9],records[9:]):
            check(all(c[k]==b[k] for k in ('commands','macs','vector','stage')) and b['cycles']>0,'work mismatch')
        save('metrics.csv',records);save('outputs.csv',outputs)
    print('PASS',len(ref),'values per run')
if __name__=='__main__':main()

