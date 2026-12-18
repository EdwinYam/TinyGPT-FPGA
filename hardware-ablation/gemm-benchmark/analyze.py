from pathlib import Path
import hashlib,csv,re,sys
shapes=[(128,128),(352,128),(128,352)]
def vectors(r):
    return [hashlib.shake_256(f'gemm-r{r}-t{t}'.encode()).digest(352) for t in range(4)]
def inputs(out):
    with (out/'inputs.hex').open('w') as f:
        for r in range(5):
            v=vectors(r)
            for k in range(0,352,4):
                f.write(b''.join(x[k:k+4] for x in v)[::-1].hex()+'\n')
def signed(x):
    return x if x<128 else x-256
def weights():
    w=[]
    for page in range(44):
        for col in range(512):
            x=(page<<9)^col^page^0x59af
            w.extend((signed(x&255),signed(x>>8)))
    return w
def quant(x):
    v=(abs(x)+512)//1024
    return min(127,max(-128,-v if x<0 else v))&255
def analyze(out,n):
    log=(out/'measure.log').read_text()
    samples=re.findall(r'OUT,(\d),(\d),(\d+),([a-fA-F0-9]{126})\b',log)
    assert len(samples)==380,(len(samples),log[-400:])
    w=weights()
    rows=[]
    i=0
    for r in range(5):
        vectors8=[list(map(signed,x)) for x in vectors(r)[:n]]
        for s,(m,k) in enumerate(shapes):
            raw=[sum(a*b for a,b in zip(w[j*k:j*k+k],v)) for j in range(m) for v in vectors8]
            ref=bytes(map(quant,raw))
            actual=bytearray()
            for block in range(m//8):
                rr,ss,addr,h=samples[i]
                i+=1
                assert (int(rr),int(ss),int(addr))==(r,s,block)
                status=int(h[:6],16)
                assert status==0xca0026+(n<<12)+(s<<10)+16*((r*3+s+1)%2),(r,s,block,h)
                counters=[int(h[j:j+8],16) for j in range(6,62,8)]
                if not block: first=counters
                assert counters==first
                actual.extend(bytes.fromhex(h[62:])[::-1][:8*n])
            err,checked,total,active,start,stall,count=first
            assert (err,checked,count,active)==(0,m*k//2,m*k//8,m*k//4),first
            assert total==active+start+stall+6,first
            if ref!=actual:
                bad=[j for j,x in enumerate(ref) if x!=actual[j]]
                raise ValueError((r,s,len(bad),bad[:10],ref[:32].hex(),actual[:32].hex(),first))
            rate=m*k*50/total
            rows.append([r,m,k,n,total,active,start,stall,6,rate,rate*n,100*active/total,100*active/(active+stall),m*n,sum(v>=130560 or v<=-131584 for v in raw),sum(abs(v)%1024==512 for v in raw)])
    with (out/'metrics.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['trial','M','K','tokens','cycles','active','startup','stall','drain','MB_s','MMAC_s','util_pct','steady_pct','checked_outputs','saturated','ties']]+rows)
    print('PASS',n,rows[:3],flush=True)
if __name__=='__main__': analyze(Path(sys.argv[1]),int(sys.argv[2]))
