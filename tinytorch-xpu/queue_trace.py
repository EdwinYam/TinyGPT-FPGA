"""Generate ModelSim bus transactions from the real C++ compiled TinyTorch graph."""
from resident_demo import trace, Session
from pathlib import Path

with Session('cpu') as s, (Path(__file__).parent/'build/v03m/graph.bus').open('w') as f:
    trace(s)
    def bus(op,addr,values):
        for i,value in enumerate(values):
            print(op,addr+4*i,int(value)&0xffffffff,file=f)
    bus(1,4096,s.code[True]+s.code[False])
    for i,x in s.leaves.items():
        bus(1,262144+4*s.address[i],x.view('uint16').flat)
    for seq,(train,n) in enumerate([(True,1),(False,1),(True,100),(True,1000),(False,1000)]):
        pc=0 if train else len(s.code[True])//4
        bus(1,8448+seq*16,[pc<<8,n,0,0])
        bus(1,8196,[seq+1])
        bus(2,8200,[seq+1])
        bus(0,8704+seq*16,[seq,0])
        bus(0,8716+seq*16,[n*(294 if train else 42)])
        for j in range(n):
            out=s.submit(train,fetch=None if j==n-1 else ()).result()
        for name,values in out.items():
            slot=s.idx[s.outputs[train][name]]
            bus(0,262144+4*s.address[slot],values.view('uint16').flat)
        bus(1,8204,[seq+1])
