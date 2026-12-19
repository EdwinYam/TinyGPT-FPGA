"""Verify archived hardware captures against the C++ traces and hand-specified math."""
from pathlib import Path
import csv
import sys
from collections import defaultdict

root=Path(__file__).resolve().parent
def check(ok,msg):
    if not ok:
        raise ValueError(msg)

def rows(name):
    with (root/"data"/name).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def trace():
    expected=defaultdict(dict)
    regs=defaultdict(dict)
    for path in (root/"images").glob("*.bus"):
        for line in path.read_text().splitlines():
            k,a,v=map(int,line.split())
            if k==2:
                if a>=262144:
                    expected[path.stem][(a-262144)//4]=(v^32768)-32768
                else:
                    regs[path.stem][a]=v
    return expected,regs

def board(regs):
    results=defaultdict(dict)
    for r in rows("outputs.csv"):
        dest=results[r["name"]]
        addr=int(r["address"])
        check(addr not in dest,"duplicate read")
        dest[addr]=int(r["value"])
    captures=rows("board.csv")
    check(len(captures)==11 and {r["name"] for r in captures}==set(regs),"suite")
    stats={}
    for r in captures:
        name=r.pop("name")
        s={k:int(v) for k,v in r.items()}
        stats[name]=s
        observed={4:s["pc"]*65536+s["error"]*256,12:s["issued"],16:s["macs"],
                  20:s["vector"],32:s["events"]}
        check(observed==regs[name],(name,observed))
        check(s["words"]==len(results.get(name,{})),name)
    simulation={}
    for line in (root/"data/modelsim.txt").read_text().splitlines():
        if line.startswith("# PASS ") and not line.startswith("# PASS ALL"):
            fields=line.split()
            simulation[fields[2]]=tuple(int(w.split("=")[1]) for w in fields[3:])
    check(simulation=={name:(s["words"],s["cycles"],s["parallel_issue"])
                       for name,s in stats.items()},"ModelSim/hardware mismatch")
    serial,parallel=stats["serial"],stats["overlap"]
    check(serial["parallel_issue"]==0 and parallel["parallel_issue"]==1024,"issue")
    check(serial["cycles"]>parallel["cycles"],"timing")
    print("Parallel speedup %.5fx, time saved %.3f%%" %
          (serial["cycles"]/parallel["cycles"],100*(1-parallel["cycles"]/serial["cycles"])))
    return results

def training(values):
    # Direct math, independent of simulator instruction decoding.
    def flat(a):
        return [x for row in a for x in row]
    def transpose(a):
        return list(zip(*a))
    def mm(a,b):
        return [[sum(x*y for x,y in zip(row,col))//256 for col in transpose(b)] for row in a]
    def point(a,b,fn):
        return [[fn(x,y) for x,y in zip(u,v)] for u,v in zip(a,b)]
    def relu(a):
        return [[max(x,0) for x in row] for row in a]
    def test(bank,offset,a):
        for i,x in enumerate(flat(a)):
            check(values[bank*8192+offset+i]==x,(bank,offset,i,x))
    def loss(p):
        return sum((x-y)**2 for x,y in zip(flat(p),flat(target)))/(2*256**2)
    x=[[256,0,128],[0,256,128],[256,256,0],[-256,128,256]]
    w=[[128,-64],[64,128],[-32,64]]
    target=[[256,0],[0,256],[256,256],[0,128]]
    z=mm(x,w)
    out=relu(z)
    dz=point(z,target,lambda v,t:v-t if v>0 else 0)
    dw=mm(transpose(x),dz)
    dx=mm(dz,transpose(w))
    w1=point(w,dw,lambda v,g:v-g//8)
    out1=relu(mm(x,w1))
    for item in [(2,0,z),(3,0,out),(6,0,dz),(7,0,dw),(2,64,dx),(4,64,w1),(3,128,out1)]:
        test(*item)
    print("Half summed squared error %.8f -> %.8f"%(loss(out),loss(out1)))
    check(loss(out1)<loss(out),"SGD")
    print("Updated W",w1)

expected,regs=trace()
check(sum(map(len,expected.values()))==3197,"missing C++ traces")
if "--sim-only" in sys.argv:
    results=expected
else:
    results=board(regs)
    check(results==expected,"trace mismatch")
check(results["serial"]==results["overlap"],"ordering")
training(results["train"])
print("PASS 3197 words, serial/parallel equivalence and 56 independently checked training values")

