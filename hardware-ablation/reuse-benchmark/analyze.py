import sys,csv,re
from pathlib import Path
from generate import activation
def golden(n):
    # Group the signed input bytes by position in the repeating activation vector.
    signed=[x if x<128 else x-256 for x in range(256)]
    weights=[0]*128
    for page in range(8192):
        key=((page&127)<<9) ^ ((page>>7)<<10) ^ (page&1023) ^ 0x59af
        for col in range(512):
            x=key^col
            k=(2*col)%128
            weights[k]+=signed[x&255]
            weights[k+1]+=signed[x>>8]
    refs=[]
    for t in range(n):
        v=activation(t)
        refs.append([sum(weights[i]*signed[v[i]] for i in range(j,128,4))&0xffffffff for j in range(4)])
    assert len(set(map(tuple,refs)))==n
    return refs

def analyze(out,n):
    refs=golden(n)
    samples=re.findall(r'RESULT,(\d),(\d),([a-fA-F0-9]{94})\b',(out/'measure.log').read_text())
    assert len(samples)==n*5, samples[:1]
    rows=[]
    for i,(r,t,h) in enumerate(samples):
        r,t=int(r),int(t)
        assert (r,t)==divmod(i,n)
        flags=int(h[:6],16)
        assert flags==0xca0026+(n<<12)+(t<<10)+16*(r%2),h
        errors,checked,total,active,startup,stall,count,*sums=[int(h[k:k+8],16) for k in range(6,94,8)]
        assert (errors,checked,count,active)==(0,4194304,1048576,2097152)
        assert total==startup+active+stall+2
        assert sums==refs[t],(r,t,sums,refs[t])
        mb=8388608*50/total
        row=[r,n,total,active,startup,stall,2,mb,mb*n,active*100/total,active*100/(active+stall),errors]
        if t==0: rows.append(row)
        else: assert row==rows[-1]
    with (out/'metrics.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['trial','tokens','cycles','active','startup','stall','drain','MB_s','MMAC_s','util_pct','steady_pct','errors']]+rows)
    print('PASS',rows[0],'spread',max(a[2] for a in rows)-min(a[2] for a in rows))
if __name__=='__main__': analyze(Path(sys.argv[1]),int(sys.argv[2]))
