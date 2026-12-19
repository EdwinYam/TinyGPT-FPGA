"""Check paired D4 and D5 captures, then calculate fair per-output metrics."""
import csv
from pathlib import Path
from statistics import mean
from math import ceil

D = Path(__file__).resolve().parent / "data"
HZ = 110_000_000

def read(name):
    with (D / (name+".csv")).open(encoding="utf-8-sig") as f:
        return [{k:int(v,16 if k=="checksum" else 10) for k,v in row.items()}
                for row in csv.DictReader(f)]

def require(ok, detail):
    if not ok:
        raise ValueError(detail)

def write(name,rows):
    with (D/(name+".csv")).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

def by_output(tag):
    rows=read(tag+"-out")
    index={(r["run"],r["seed"],r["position"]):r for r in rows}
    require(len(rows)==len(index)==768,tag)
    return index

base=by_output("d4")
pair=by_output("d5")
metrics=[]
positions=[]
for run in range(3):
    for seed in (9707,785):
        for p in range(128):
            key=(run,seed,p)
            a,b=base[key],pair[key]
            for field in ("token","maxlogit","checksum"):
                require(a[field]==b[field]==base[0,seed,p][field],(key,field,a,b))
            require(b["cycles"]==pair[run,10492-seed,p]["cycles"],key)
            # The internal RESTART cycle is outside the position timer.
            t1,t2=[(x["cycles"]+int(p>0))*1000/HZ for x in (a,b)]
            positions.append(dict(run=run,seed=seed,position=p,d4_ms=t1,d5_ms=t2,
                                  delta_ms=t2-t1,slowdown_pct=100*(t2/t1-1)))
print("PASS 768 output triples, including lane swap")

for batch,tag,index in ((1,"d4",base),(2,"d5",pair)):
    counts=read(tag+"-counts")
    require(len(counts)*batch==6,tag)
    commands=set()
    for r in counts:
        run,seed=r["run"],r["seed_a"]
        commands.add((run,seed))
        expect=(785,9707) if run==1 else (9707,785)
        require((seed,r["seed_b"])==expect if batch==2 else r["seed_b"]==0,tag)
        def eq(x,y):
            require(x==y,(tag,run,seed,x,y))
        eq(r["signature"],0x44340001)
        eq(r["tokens"],128)
        eq(r["restart"],127)
        eq(r["cycles"],sum(index[run,seed,p]["cycles"] for p in range(128)))
        eq(r["cycles"],sum(r[k] for k in ("attn_block","mlp","embedding","head","final")))
        eq(sum(r[f"layer{i}"] for i in range(24)),r["mlp"]+r["attn_block"])
        eq(r["read_beats"],16*r["bursts"])
        eq(r["read_beats"],r["kv_beats"]+r["load_beats"]+r["matrix_beats"])
        eq(r["matrix_beats"],r["mlp_beats"]+r["proj_beats"]+r["head_beats"])
        eq(r["kv_beats"],batch*768*sum(range(128)))
        eq(r["write_beats"],batch*768*128)
        eq(r["attention_issue"],batch*24*14*4*sum(range(2,129)))
        if batch==1:
            reference=r
        else:
            for k in ("matrix_beats","scales","mlp_beats","proj_beats","head_beats"):
                eq(r[k],reference[k])
            eq(r["mac_issue"],reference["mac_issue"]*2)
            eq(r["load_beats"],reference["load_beats"]+112*128)
        n=batch*128
        seconds=(r["cycles"]+r["restart"])/HZ
        metrics.append(dict(board=tag,run=run,seed_a=seed,seed_b=r["seed_b"],
            core_tok_s=n/seconds,wall_tok_s=n*1000/r["wall_ms"],sequence_ms=seconds*1000,
            mean_ms=seconds*1000/128,issue_pct=r["mac_issue"]*100/r["matrix"],
            matrix_MB_token=32*r["matrix_beats"]/1e6/n,
            read_MB_token=32*r["read_beats"]/1e6/n,
            matrix_GBs=32*r["matrix_beats"]*HZ/r["matrix"]/1e9,
            matrix_ms_step=r["matrix"]/HZ*1000/128,
            att_ms_step=r["attention"]/HZ*1000/128,
            stream_ms_step=r["stream"]/HZ*1000/128))
    eq(len(commands),len(counts))
    series=[m for m in metrics if m["board"]==tag]
    print(tag,{k:round(mean(m[k] for m in series),5) for k in list(series[0])[4:]})
    print("wall aggregate",768000/sum(r["wall_ms"] for r in counts))
    for seed in (9707,785):
        times=[p[tag+"_ms"] for p in positions if p["seed"]==seed]
        itl=[v for j,v in enumerate(times) if j%128]
        print(seed,"first, ITL, ITL p95, last",*(round(x,5) for x in
            (mean(times[::128]),mean(itl),sorted(itl)[ceil(.95*len(itl))-1],mean(times[127::128]))))
print("PASS 9 snapshots, one matrix stream per pair, twice the MAC issues")
write("summary",metrics)
write("latency",positions)
