"""Full readback per single and per batch boundary. CPU executes identical ordered graphs."""
import csv, json
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter_ns as clock
from resident_demo import trace,Session
from tinytorch.graph_queue import GraphQueue,write,Ring
from tinytorch.link import Jtag

dest = Path(__file__).parent/'data'/'v03'
def save(name,rows):
    with (dest/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

def check(ok,reason):
    if not ok:
        raise RuntimeError(reason)

def dma():
    rows=[]
    with closing(Jtag(GraphQueue.script)) as link:
        ring=Ring(link)
        for n in (64,1024,4096):
            for trial in range(3):
                payload=[(i*331+trial+17)&65535 for i in range(n)]
                start=clock()
                link.run([write(32768,payload)])
                ring.publish([(1,1,61440,n)])
                _,a,_=ring.drain()
                link.run([write(32768,[0]*n)])
                ring.publish([(2,1,61440,n)])
                _,b,back=ring.drain([f'R 32768 {n}'])
                elapsed=(clock()-start)/1000
                check(payload==back,'DMA corruption')
                for direction,cq in zip(('upload','download'),(a,b)):
                    _,_,ticks,words=cq[0]
                    check(words==n,'short DMA')
                    rows.append(dict(direction=direction,trial=trial,words=n,ticks=ticks,
                        local_MB_s=2*n*50/ticks,roundtrip_with_clear_us=elapsed))
    save('dma.csv',rows)
    print('DMA PASS',rows[-1],flush=True)

def cases():
    yield 'cold',True,1,1
    for train in (True,False):
        for i in range(20):
            yield 'single',train,1,1
        for n in (100,1000):
            for i in range(5):
                yield 'loop',train,n,1
        yield 'ring',train,1,16
        yield 'async',train,1,4

def run(board):
    rows=[]
    outputs=[]
    start=clock()
    with (GraphQueue() if board else Session('cpu')) as s:
        trace(s)
        ready=clock()
        for trial,(case,train,n,batch) in enumerate(cases()):
            begin=clock()
            if board:
                if case=='ring':
                    s.ring.publish([(s.pc[train]<<8,n,0,0)]*batch)
                else:
                    for _ in range(batch):
                        s.submit(train,n)
                issued=clock()
                result,polls,cq=s.collect(train)
                end=clock()
                ticks=sum(c[2] for c in cq)
                cycles=sum(c[3] for c in cq)
                check(len(cq)==batch and cycles==n*batch*(294 if train else 42),'core work')
            else:
                pending=[s.submit(train,fetch=() if i+1<n*batch else None) for i in range(n*batch)]
                issued=clock()
                result=pending[-1].result()
                end=clock()
                cycles=ticks=polls=0
            wall=(end-(start if case=='cold' else begin))/1000
            rows.append(dict(device=s.device,trial=trial,case=case,mode='train' if train else 'infer',
                repeat=n,batch=batch,wall_us=wall,per_graph_us=wall/(n*batch),
                setup_us=(ready-start)/1000 if case=='cold' else 0,
                submit_us=(issued-begin)/1000,collect_us=(end-issued)/1000,
                noncore_us=wall-cycles/50 if board else '',polls=polls,ticks=ticks,cycles=cycles))
            outputs.append({k:v.flatten().tolist() for k,v in result.items()})
    return rows,outputs

def main():
    dest.mkdir(exist_ok=True,parents=True)
    cpu,expected=run(False)
    print('CPU PASS',len(cpu),flush=True)
    fpga,actual=run(True)
    save('metrics.csv',cpu+fpga)
    (dest/'outputs.json').write_text(json.dumps(dict(cpu=expected,xpu=actual),indent=1))
    for i,(a,b) in enumerate(zip(expected,actual)):
        check(a==b,f'mismatch {i} {a} {b}')
    check(len(actual)==len(expected),'length')
    print('PASS',sum(len(v) for a in actual for v in a.values()),'values',flush=True)
    for rows in (cpu,fpga):
        print(rows[0]['device'],'cold',rows[0]['wall_us'])
        for mode in ('train','infer'):
            for n in (1,100,1000):
                group=[r for r in rows if r['mode']==mode and r['case'] in ('single','loop') and r['repeat']==n]
                print(mode,n,*[median(r[k] for r in group) for k in ('per_graph_us','submit_us','collect_us')],flush=True)
    dma()

if __name__=='__main__':
    main()
