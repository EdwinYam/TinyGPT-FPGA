"""Optional Linux transport for an exclusive, uncached 512 KiB UIO map."""
import ctypes as c
import mmap
import os
import re
from time import monotonic
from .link import ROOT
from .graph_queue import GraphQueue

class Uio:
    def __init__(self,path):
        if not re.fullmatch(r'/dev/uio[0-9]+',path):
            raise ValueError('expected /dev/uioN')
        lib=c.CDLL(str(ROOT/'build/mmio.so'))
        self.read=lib.mmio_read
        self.read.argtypes=[c.c_void_p]
        self.read.restype=c.c_uint32
        self.write=lib.mmio_write
        self.write.argtypes=[c.c_void_p,c.c_uint32]
        self.write.restype=None
        fd=os.open(path,os.O_RDWR|os.O_SYNC)
        try:
            self.mem=mmap.mmap(fd,524288,flags=mmap.MAP_SHARED,
                               prot=mmap.PROT_READ|mmap.PROT_WRITE)
        finally:
            os.close(fd)
        self.base=c.addressof(c.c_uint32.from_buffer(self.mem))
        if self.read(self.base+8192)!=0x58505533:
            self.close()
            raise RuntimeError('incorrect device ID')

    def run(self,lines):
        out=[]
        for line in lines:
            op,*tokens=line.split()
            addr,*values=map(int,tokens)
            if op=='WAIT':
                deadline=monotonic()+10
                polls=1
                while self.read(self.base+8200)!=addr:
                    if self.read(self.base+8208) or monotonic()>deadline:
                        raise RuntimeError('queue fault or timeout')
                    polls+=1
                if self.read(self.base+8208):
                    raise RuntimeError('queue fault')
                out.append(polls)
                continue
            n=values[0] if op=='R' else len(values)
            if addr%4 or n<1 or addr<4096 or addr+4*n>524288:
                raise ValueError('invalid MMIO range')
            if op=='R':
                out.extend(self.read(self.base+addr+4*i) for i in range(n))
            elif op=='W':
                for i,v in enumerate(values):
                    self.write(self.base+addr+4*i,v)
            else:
                raise ValueError('unknown operation')
        return out

    def close(self):
        self.mem.close()

class HpsQueue(GraphQueue):
    def __init__(self,path):
        super().__init__()
        self.path=path

    def _connect(self):
        return Uio(self.path)
