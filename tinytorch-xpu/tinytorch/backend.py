"""Graph lowering to XPU-0 runtime. No NumPy fallback kernels."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import os
import shutil
import subprocess
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
profiles = []
OP = dict(leaf=0, mm=1, add=2, sub=3, mul=4, relu=5, copy=6, sum=7, mask=8, scale=9)

def topo(roots, cached=False):
    seen, order = set(), []
    def visit(t):
        if t in seen:
            return
        seen.add(t)
        if not (cached and t._data is not None):
            for p in t.parents:
                visit(p)
        order.append(t)
    for root in roots:
        visit(root)
    return order

def lower(roots):
    rows, owners, indices, banks = [], [], {}, []
    used = [0]*8
    def allocate(t, op, m, k, n, flags=0, a=-1, b=-1, q=0):
        avoid = {banks[j] for j in (a,b) if j>=0}
        count = 1 if op=='sum' else m*n
        choices = [i for i in range(8) if i not in avoid and used[i]+count<=8192]
        if not choices:
            raise MemoryError('graph exceeds XPU-0 bank capacity, split the graph')
        bank = min(choices,key=lambda i:used[i])
        used[bank]+=count
        line = f'{OP[op]} {bank} {m} {k} {n} {flags} {a} {b} {q}'
        if op=='leaf':
            line+=' '+' '.join(map(str,t._data.ravel().tolist()))
        rows.append(line)
        banks.append(bank)
        owners.append(t)
        return len(rows)-1
    for t in topo(roots,cached=True):
        m,n=t.shape
        if t._data is not None:
            indices[t]=allocate(t,'leaf',m,1,n)
            continue
        a=indices[t.parents[0]]
        b=indices[t.parents[1]] if len(t.parents)==2 else -1
        if b>=0 and banks[b]==banks[a]:
            u,v=t.parents[1].shape
            b=allocate(None,'copy',u,1,v,a=b)
        if t.op=='sum':
            m,n=t.parents[0].shape
        indices[t]=allocate(t,t.op,m,t.k,n,t.flags,a,b,t.q)
    count=sum(t is None or t._data is None for t in owners)
    if count>255 or len(rows)>1024:
        raise ValueError('command buffer capacity exceeded')
    return rows,owners,count

def execute(roots,stage):
    start=perf_counter_ns()
    if not roots or all(t._data is not None for t in roots):
        return
    device=roots[0].device
    if any(t.device!=device for t in roots):
        raise ValueError('mixed device')
    rows,owners,count=lower(roots)
    worker=ROOT/'build'/('worker.exe' if os.name=='nt' else 'worker')
    if not worker.exists():
        raise RuntimeError('build the C++ worker first')
    with TemporaryDirectory(dir=ROOT/'build') as tmp:
        path=Path(tmp)
        (path/'build').mkdir()
        if device=='xpu':
            shutil.copyfile(ROOT.parent/'xpu0/runtime/board.tcl',path/'board.tcl')
        (path/'graph.txt').write_text(str(len(rows))+'\n'+'\n'.join(rows)+'\n')
        proc=subprocess.run([str(worker),device],cwd=path,stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,timeout=180,
                            env=dict(os.environ,TEMP=tmp,TMP=tmp))
        if proc.returncode:
            raise RuntimeError(proc.stdout.decode(errors='replace')[-1800:])
        lines=(path/'result.txt').read_text().splitlines()
        elapsed,*stats=lines[0].split()
        cycles,inst,macs,elems,busy,stalls,parallel=map(int,stats)
        if inst!=count or (device=='xpu' and not cycles):
            raise RuntimeError('incomplete submission')
        results={}
        for line in lines[1:]:
            i,*values=map(int,line.split())
            if i in results or not 0<=i<len(owners):
                raise RuntimeError('unexpected readback')
            results[i]=np.array(values,dtype=np.int16)
        expected={i for i,t in enumerate(owners) if t is None or t._data is None}
        if expected!=set(results):
            raise RuntimeError('missing node')
        decoded={owners[i]:v.reshape(owners[i].shape) for i,v in results.items() if owners[i] is not None}
        for t,v in decoded.items():
            t._data=v
    profiles.append(dict(stage=stage,device=device,runtime_us=float(elapsed),cycles=cycles,
        core_us=cycles/50 if device=='xpu' else None,commands=inst,macs=macs,
        vector=elems,busy_overlap=busy,stalls=stalls,parallel=parallel,
        wall_ms=(perf_counter_ns()-start)/1e6))
