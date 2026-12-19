"""Compiled graph replay. One live plan and one in-order submission queue per session."""
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter_ns
import os,subprocess
import numpy as np
from .link import Jtag,ROOT
from .backend import lower

def us(start):
    return (perf_counter_ns()-start)/1000

class Session:
    script = 'persistent/session.tcl'
    def _connect(self):
        return Jtag(self.script)

    def __init__(self,device):
        if device not in ('cpu','xpu'):raise ValueError('device')
        self.device=device
        self.worker=self.jtag=self.pool=None
        self.compiled=self.failed=False
        self.last=None
        self.history=[]
        self.start_us=self.compile_us=0

    def __enter__(self):
        if self.worker or self.compiled or self.failed:
            raise RuntimeError('create a new Session for a new device context')
        start=perf_counter_ns()
        try:
            exe=ROOT/'build'/('resident.exe' if os.name=='nt' else 'resident')
            self.worker=subprocess.Popen([str(exe),self.device],cwd=ROOT,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            self._receive('READY')
            if self.device=='xpu':self.jtag=self._connect()
            self.pool=ThreadPoolExecutor(max_workers=1)
            self.start_us=us(start)
            return self
        except BaseException:
            self.close()
            raise

    def _receive(self,tag):
        reply=self.worker.stdout.readline().split()
        if not reply or reply[0]!=tag:
            raise RuntimeError('worker: '+' '.join(reply))
        return list(map(int,reply[1:]))

    def _send(self,msg):
        self.worker.stdin.write(msg+'\n')
        self.worker.stdin.flush()

    def compile(self,train,updates,inference):
        """Train outputs precede parameter writeback. Inference uses new weights."""
        start=perf_counter_ns()
        if not self.pool or self.compiled:raise RuntimeError('one graph per session')
        if not inference or set(train)&set(inference):raise ValueError('distinct inference outputs required')
        pre=list(train.values())+list(updates.values())+list(updates)
        post=list(inference.values())
        if any(t.device!=self.device for t in pre+post):raise ValueError('mixed device')
        rows,owners,_=lower(pre+post)
        rows=[' '.join(row.split()[:9]) for row in rows]
        split=len(lower(pre)[0])
        self.idx={t:i for i,t in enumerate(owners) if t is not None}
        self.owners=owners
        self.leaves={i:t._data.copy() for i,t in enumerate(owners) if t is not None and t._data is not None}
        # Inference cannot depend on an old intermediate from the training prefix.
        for i in range(split,len(rows)):
            for p in map(int,rows[i].split()[6:8]):
                if 0<=p<split and p not in self.leaves:raise ValueError('rebuild inference from leaves')
        if any(self.idx[t]<split for t in post):raise ValueError('inference must be a fresh expression')
        if any(self.idx[p] not in self.leaves or self.idx[q] in self.leaves or p.shape!=q.shape
               for p,q in updates.items()):raise ValueError('invalid update')
        bindings=[f'{self.idx[p]} {self.idx[q]} {p.shape[0]} {p.shape[1]}' for p,q in updates.items()]
        self._send('\n'.join([f'BUILD {len(rows)} {split} {len(bindings)}',*rows[:split],*bindings,*rows[split:]]))
        self.address=self._receive('LAYOUT')
        self.code={True:self._receive('CODE'),False:self._receive('CODE')}
        self.outputs={True:{**train,**inference},False:dict(inference)}
        self.compiled=True
        self.compile_us=us(start)
        return self

    def submit(self,training=True,fetch=None,feed=None):
        """Queue one launch and return a Future. No device wait on the caller."""
        if not self.compiled or not self.pool or self.failed:raise RuntimeError('session unavailable')
        if type(training)!=bool:raise ValueError('training')
        allowed=self.outputs[training]
        names=tuple(allowed if fetch is None else fetch)
        if len(set(names))!=len(names) or any(n not in allowed for n in names):raise ValueError('fetch')
        changes={}
        for tensor,raw in (feed or {}).items():
            i=self.idx[tensor]
            data=np.asarray(raw)
            if i not in self.leaves or data.dtype!=np.int16 or data.shape!=tensor.shape:
                raise ValueError('feed expects a bound leaf and matching raw int16 array')
            changes[i]=data.copy()
        return self.pool.submit(self._run,training,names,changes,perf_counter_ns())

    def _run(self,train,names,changes,start):
        if self.failed:raise RuntimeError('earlier submission failed')
        try:
            if self.last is None:changes={**self.leaves,**changes}
            ids=[self.idx[self.outputs[train][key]] for key in names]
            lines=[f'RUN {int(train)} {len(changes)} {len(ids)}']
            tx=[]
            for i,x in changes.items():
                values=' '.join(map(str,x.ravel().tolist()))
                lines.append(f'{i} {values}')
                if self.jtag:
                    tx.append(f'W {262144+4*self.address[i]} '+' '.join(map(str,x.view(np.uint16).ravel().tolist())))
            lines.append(' '.join(map(str,ids)))
            self._send('\n'.join(lines))
            upload=self.last!=train
            if self.jtag:
                inst,*spans=self._receive('GO')
                if upload:tx.append('W 4096 '+' '.join(map(str,self.code[train])))
                tx.append('GO')
                for a,n in zip(spans[::2],spans[1::2]):tx.append(f'R {262144+4*a} {n}')
                response=self.jtag.run(tx)
            else:
                response=self._receive('OK')
                inst=len(self.code[train])//4-1
            polls,status,cycles,count,macs,elems,busy,stalls,events,parallel,*values=response
            if status!=(inst<<16) or count!=inst or (self.jtag and not cycles):
                raise RuntimeError('incomplete execution')
            result={};offset=0
            for name,i in zip(names,ids):
                shape=self.owners[i].shape
                end=offset+shape[0]*shape[1]
                result[name]=np.array(values[offset:end],dtype=np.int16).reshape(shape)
                offset=end
            if offset!=len(values):raise RuntimeError('unexpected readback')
            self.last=train
            self.history.append(dict(device=self.device,mode='train' if train else 'infer',
                host_us=us(start),cycles=cycles,core_us=cycles/50 if self.jtag else None,
                commands=count,macs=macs,vector=elems,parallel=parallel,polls=polls,
                uploaded=sum(x.size for x in changes.values()),code_words=len(self.code[train]) if self.jtag and upload else 0,
                downloaded=offset))
            return result
        except BaseException:
            self.failed=True
            raise

    def close(self):
        if self.pool:self.pool.shutdown(wait=True);self.pool=None
        if self.worker:
            if self.worker.poll() is None:
                try:self._send('QUIT')
                except BrokenPipeError:pass
            self.worker.wait(timeout=10)
            self.worker.stdin.close()
            self.worker.stdout.close()
            self.worker=None
        if self.jtag:self.jtag.close();self.jtag=None

    def __exit__(self,*args):self.close()

