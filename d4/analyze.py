"""Validate the D4 event ABI and emit auditable per-command metrics."""
import csv
from pathlib import Path
from statistics import mean


root = Path(__file__).resolve().parent
data = root / "data"
hz = 110_000_000

def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return [{k: int(v, 16 if k=="checksum" else 10) for k,v in r.items()}
                for r in csv.DictReader(stream)]

def check(condition, label):
    if not condition:
        raise ValueError(label)

ref = read(root.parent / "d3/kv128/run0.csv")
rows = read(data / "results.csv")
counts = read(data / "counters.csv")
check(len(ref)==128 and len(rows)==512 and len(counts)==131, "incomplete capture")
for i,r in enumerate(rows):
    run,p = divmod(i,128)
    check((r["run"],r["position"])==(run,p), i)
    check(all(r[k]==ref[p][k] for k in ("token","checksum","maxlogit")), (run,p,"D3 mismatch"))

phases = "embedding attn_block mlp final head".split()
layers = [f"layer{i}" for i in range(24)]
for i,r in enumerate(counts):
    run,p,n = (i,0,128) if i<3 else (3,i-3,1)
    def equal(a,b,label):
        check(a==b,(i,label,a,b))
    equal((r["run"],r["position"],r["tokens"]),(run,p,n),"command")
    equal(r["signature"],0x44340001,"ABI")
    equal(r["cycles"],sum(t["cycles"] for t in rows[run*128+p:run*128+p+n]),"cycles")
    equal(r["restart"],n-1,"restarts")
    equal(sum(r[k] for k in phases),r["cycles"],"phase partition")
    equal(sum(r[k] for k in layers),r["attn_block"]+r["mlp"],"layer partition")
    equal(r["read_beats"],16*r["bursts"],"burst accounting")
    equal(r["read_beats"],r["matrix_beats"]+r["kv_beats"]+r["load_beats"],"traffic")
    equal(r["matrix_beats"],sum(r[k+"_beats"] for k in ("head","mlp","proj")),"matrix")
    equal(r["kv_beats"],24*32*sum(range(p,p+n)),"KV reads")
    equal(r["write_beats"],24*32*n,"KV writes")
    equal(r["attention_issue"],24*14*4*sum(range(max(2,p+1),p+n+1)),"attention issues")
    check(r["outstanding_gap"]<=r["matrix_gap"]<=r["matrix"]-r["matrix_beats"],"gap")
    r.update(read_MB_tok=32*r["read_beats"]/n/1e6,
             read_GBs=32*r["read_beats"]*hz/r["cycles"]/1e9,
             matrix_GBs=32*r["matrix_beats"]*hz/r["matrix"]/1e9,
             core_tps=hz*n/r["cycles"], matrix_issue_pct=100*r["mac_issue"]/r["matrix"],
             matrix_GMACs=128*r["mac_issue"]*hz/r["cycles"]/1e9)
with (data/"metrics.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=counts[0])
    w.writeheader()
    w.writerows(counts)
print("PASS 512 D3 output triples, 131 counter snapshots")
bulk=counts[:3]
print("wall t/s",384000/sum(r["wall_ms"] for r in bulk))
print("core t/s",384*hz/sum(r["cycles"]+r["restart"] for r in bulk))
for k in counts[0]:
    print(k,round(mean(r[k] for r in bulk)/(128 if k in list(counts[0])[4:67] else 1),5),
          counts[3][k],counts[-1][k])


