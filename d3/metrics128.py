from pathlib import Path
from seqtoken import decode
import csv,statistics
d=Path('kv128')
def rows(p):return list(csv.DictReader(open(d/p)))
ref=rows('ref.csv')
lines=Path('bench128.log').read_text(errors='replace').splitlines()
steps=[l.split()[1:] for l in lines if l.startswith('STEP ')]
runs=[list(map(int,l.split()[1:])) for l in lines if l.startswith('RUN ')]
assert len(steps)==len(ref)==128 and len(runs)==3
expected=[]
bad=[]
for i,(step,r) in enumerate(zip(steps,ref)):
 a=(d/f'g_auto{i}.txt').read_text()
 b=(d/f'h_auto{i}.txt').read_text()
 tok,mx,h=a.splitlines()[-1].split()
 expected.append((tok,mx,h))
 if not (a==b and (d/f'g_auto{i}.bin').read_bytes()==(d/f'h_auto{i}.bin').read_bytes() and step[:3]==[str(i),r['id'],tok]):bad.append(i)
print("step mismatches",bad[:10],len(bad))
allcy=ms=0
for j,n,total,wall in runs:
 v=rows(f'run{j}.csv')
 diff=[i for i,r in enumerate(v) if (r['token'],r['maxlogit'],r['checksum'])!=expected[i]]
 print(j,n,total,wall,'diff',len(diff),diff[:4])
 assert n==len(v)==128 and not diff
 allcy+=total;ms+=wall
 assert abs(sum(int(r['cycles']) for r in v)-total)<300
print('core',384*110e6/allcy,'wall',384000/ms)
for a,b in [(0,8),(0,32),(32,64),(64,96),(96,128),(127,128)]:
 secs=sum(int(r['cycles']) for r in v[a:b])/110e6
 print(a,b,(b-a)/secs)
(d/'generated.txt').write_text(decode([9707]+[int(r['token']) for r in v]),encoding='utf8')
assert not bad

