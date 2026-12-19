"""One exclusive producer. Publish asynchronously and collect at an explicit fence."""
import numpy as np
from .session import Session

def write(addr, values):
    return f'W {addr} '+' '.join(map(str,values))

def segments(cursor, n):
    while n:
        size = min(n, 16-(cursor&15))
        yield (cursor&15)*16, size
        n -= size
        cursor += size

class Ring:
    def __init__(self, link):
        self.link = link
        tail, head, ack, fault = link.run(['R 8196 4'])
        if tail != head or tail != ack or fault:
            raise RuntimeError('ring not idle')
        self.tail = self.ack = tail

    def publish(self, descriptors):
        n = len(descriptors)
        if not 1 <= n <= 16-((self.tail-self.ack)&31):
            raise BufferError('insufficient completion credits')
        if any(len(d)!=4 or any(not 0<=v<2**32 for v in d) for d in descriptors):
            raise ValueError('descriptor')
        tx = []
        i = 0
        for offset, length in segments(self.tail,n):
            tx.append(write(8448+offset, (v for d in descriptors[i:i+length] for v in d)))
            i += length
        tail = (self.tail+n)&31
        self.link.run(tx+[write(8196,[tail])])
        self.tail = tail
        return tail

    def drain(self, reads=()):
        n = (self.tail-self.ack)&31
        if not n:
            raise RuntimeError('empty queue')
        tx = [f'WAIT {self.tail}']
        tx.extend(f'R {8704+off} {4*k}' for off,k in segments(self.ack,n))
        tx.extend(reads)
        tx.append(write(8204,[self.tail]))
        polls,*words = self.link.run(tx)
        cq = [words[i:i+4] for i in range(0,4*n,4)]
        first = self.ack
        self.ack = self.tail
        for i,(seq,status,ticks,total) in enumerate(cq):
            if seq != ((first+i)&31) or status or not ticks:
                raise RuntimeError(f'completion {cq}')
        return polls,cq,words[4*n:]

class GraphQueue(Session):
    script = 'queue/session.tcl'
    def __init__(self):
        super().__init__('xpu')

    def compile(self,*args):
        super().compile(*args)
        self.ring = Ring(self.jtag)
        code = self.code[True]+self.code[False]
        if len(code)>1024:
            raise ValueError('combined graph exceeds instruction RAM')
        self.pc = {True:0, False:len(self.code[True])//4}
        self.jtag.run([write(4096,code)]+[
            write(262144+4*self.address[i],x.view(np.uint16).flat)
            for i,x in self.leaves.items()])
        return self

    def submit(self, training=True, repeat=1):
        if type(training)!=bool or not 1<=repeat<=1000000:
            raise ValueError('graph or repeat')
        return self.ring.publish([(self.pc[training]<<8,repeat,0,0)])

    def collect(self, training=True):
        out = self.outputs[training]
        reads = [f'R {262144+4*self.address[self.idx[t]]} {np.prod(t.shape)}' for t in out.values()]
        polls,cq,raw = self.ring.drain(reads)
        result = {}
        for name,t in out.items():
            n = int(np.prod(t.shape))
            result[name] = np.asarray(raw[:n],dtype=np.uint16).view(np.int16).reshape(t.shape)
            raw = raw[n:]
        if raw:
            raise RuntimeError('surplus data')
        return result,polls,cq

    def close(self):
        try:
            if self.jtag and hasattr(self,'ring') and self.ring.ack!=self.ring.tail:
                self.ring.drain()
        finally:
            super().close()
