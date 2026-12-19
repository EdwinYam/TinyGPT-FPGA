"""Offline validation and throughput/latency analysis for the D6 board study."""
import csv
from pathlib import Path
from statistics import mean
from math import ceil

D=Path(__file__).resolve().parent/"data"
HZ=110_000_000
masks={"d5":0,"serial":0,"residual":5,"swiglu":2,"d6":7}

def check(condition,detail):
    if not condition:
        raise ValueError(detail)

def read(name):
    with (D/(name+".csv")).open(encoding="utf-8-sig") as f:
        return [{k:(v if k=="mode" else int(v,16 if k=="checksum" else 10)) for k,v in row.items()}
                for row in csv.DictReader(f)]

def save(name,rows):
    with (D/(name+".csv")).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

def main():
    extras=read("d6-scheduler")
    sched={(e["mode"],e["run"]):e for e in extras}
    check(len(sched)==len(extras)==12,"scheduler snapshot count")
    baseline={}
    table=[]
    latency=[]
    for mode,mask in masks.items():
        out=read(mode+"-out")
        index={(r["run"],r["seed"],r["position"]):r for r in out}
        check(len(index)==len(out)==768,mode)
        counts=read(mode+"-counts")
        check([r["run"] for r in counts]==[0,1,2],mode)
        itl=[]
        ttft=[]
        for r in counts:
            run=r["run"]
            a,b=r["seed_a"],r["seed_b"]
            check((a,b)==((785,9707) if run==1 else (9707,785)),"lane swap")
            def eq(x,y,label):
                check(x==y,(mode,run,label,x,y))
            eq(r["signature"],0x44340001,"D4")
            eq(r["tokens"],128,"pairs")
            eq(r["restart"],127,"restart")
            eq(r["cycles"],sum(r[k] for k in ("embedding","attn_block","mlp","final","head")),"phase sum")
            eq(r["attn_block"]+r["mlp"],sum(r[f"layer{i}"] for i in range(24)),"layer sum")
            eq(r["read_beats"],16*r["bursts"],"burst")
            eq(r["read_beats"],r["matrix_beats"]+r["load_beats"]+r["kv_beats"],"traffic")
            eq(r["kv_beats"],2*768*sum(range(128)),"KV")
            eq(r["write_beats"],2*768*128,"KV store")
            eq(r["matrix_beats"],1018583680,"one weight stream")
            eq(r["mac_issue"],987621376,"paired MAC")
            if mode=="d5" and run==0:
                ref=r
            for key in ("read_beats","load_beats","attention_issue","scales","matrix_beats"):
                eq(r[key],ref[key],key)
            n=128*24*2*sum(size for bit,size in [(1,896),(2,4864),(4,896)] if mask&bit)
            eq(r["stream"]+n+mask.bit_count()*128*24*2*11,ref["stream"],"serialized STREAM reduction")
            if mode!="d5":
                s=sched[mode,run]
                eq(s["mask"],mask,"control")
                eq(s["issued"],n,"issue")
                eq(s["stores"],n,"retire")
                eq(s["fences"],mask.bit_count()*24*128,"join")
                check(0<=s["with_mac"]<=s["in_mat"]<=n,"concurrency")
                if mask:
                    check(s["with_mac"]>0 and s["join_cycles"]>0,"overlap")
            ticks=0
            for p in range(128):
                t=index[run,a,p]["cycles"]
                eq(t,index[run,b,p]["cycles"],"pair latency")
                ticks+=t
                ms=(t+int(p>0))*1000/HZ
                (itl if p else ttft).append(ms)
                for seed in (a,b):
                    x=index[run,seed,p]
                    fields=tuple(x[k] for k in ("token","checksum","maxlogit"))
                    if mode=="d5" and run==0:
                        baseline[seed,p]=fields,ms
                    eq(fields,baseline[seed,p][0],(seed,p))
                    latency.append(dict(mode=mode,run=run,seed=seed,position=p,ms=ms))
            eq(ticks,r["cycles"],"timer")
        seconds=sum(r["cycles"]+r["restart"] for r in counts)/HZ
        def step(key):
            return sum(r[key] for r in counts)/HZ/384*1000
        row=dict(mode=mode,core_tps=768/seconds,wall_tps=768000/sum(r["wall_ms"] for r in counts),
                 sequence_tps=384/seconds,ms=seconds*1000/384,first=mean(ttft),itl=mean(itl),
                 p95=sorted(itl)[ceil(.95*len(itl))-1],last=mean(itl[126::127]),
                 matrix=step("matrix"),stream=step("stream"),attention=step("attention"),
                 mlp=step("mlp"),join_ms=sum(e["join_cycles"] for e in extras if e["mode"]==mode)*1000/HZ/384)
        table.append(row)
        print(mode,*[f"{k}={v:.5f}" for k,v in list(row.items())[1:]])
    save("summary",table)
    save("latency",latency)
    print("PASS 3840 output triples, 15 D4 snapshots and 12 scheduler snapshots")
    print("Throughput change %, latency change %",100*(table[-1]["core_tps"]/table[0]["core_tps"]-1),
          100*(table[-1]["ms"]/table[0]["ms"]-1))

if __name__=="__main__":
    main()
