"""Offline bit-exact reference and 50 MHz issue counters."""
import re,csv,sys,statistics
from pathlib import Path

def reference():
    sums=[0]*8
    signed=[(n^128)-128 for n in range(256)]
    act=[signed[(i*73+19)%256] for i in range(128)]
    for page in range(8192):
        mask=((page&127)<<9) ^ ((page>>7)<<10) ^ (page&1023) ^ 0x59af
        for col in range(512):
            x=mask^col
            i=2*col
            sums[i%8]+=signed[x&255]*act[i%128]
            sums[i%8+1]+=signed[x>>8]*act[i%128+1]
    return {8:[v&0xffffffff for v in sums],4:[(sums[j]+sums[j+4])&0xffffffff for j in range(4)]+[0]*4}

def analyze(out):
    ref=reference()
    print('expected sums',ref)
    samples=re.findall(r'RESULT,(\d),([a-fA-F0-9]{126})\b',(out/'measure.log').read_text())
    assert [n for n,h in samples]==list('0123456789'),samples
    rows=[]
    for n,h in samples:
        flag=int(h[:6],16)
        err,checked,t,a,s,w,count,*sums=[int(h[i:i+8],16) for i in range(6,len(h),8)]
        mode=int(n)%2
        lanes=4<<mode
        print(n,hex(flag),err,checked,t,a,s,w,count,sums)
        assert flag==0xca0026+16*mode and err==0 and checked==4194304
        assert count==1048576 and a*lanes==8388608 and sums==ref[lanes]
        assert t==s+a+w+2
        rows.append([n,lanes,t,a,s,w,2,8388608*50/t,100*a/t,100*a/(a+w),err])
    with (out/'metrics.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['run','lanes','cycles','active','startup','stall','drain','MB_s','util_pct','steady_util_pct','errors']]+rows)
    for subset in (rows[::2],rows[1::2]):
        print('median',list(map(statistics.median,zip(*(r[1:] for r in subset)))))
        print('cycle spread',max(r[2] for r in subset)-min(r[2] for r in subset))
if __name__=='__main__':
    analyze(Path(sys.argv[1]))
