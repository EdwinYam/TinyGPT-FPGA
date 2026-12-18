from seqtoken import decode
from pathlib import Path
import csv,math
d=Path("rescue")
def rows(p):return list(csv.DictReader(open(p)))
gold=rows(d/'ref.csv');auto=[int(r['token']) for r in gold if r['tag'].startswith('auto')]
print("Expected:",ascii(decode([9707]+auto)))
b=rows(Path('self16/bfseq.csv'));h=[r for r in gold if r['tag'].startswith('s')]
assert len(h)==len(b)==93 and all((r['id'],r['pos'],r['target'])==(s['id'],s['pos'],s['target']) for r,s in zip(h,b))
for x in (b,h):
 print('PPL',math.exp(sum(float(r['nll']) for r in x)/len(x)), 'hits',sum(r['token']==r['target'] for r in x))
print('matches BF16',sum(r['token']==s['token'] for r,s in zip(b,h)))
bf={r['id']:r['bf16'] for p in ['awq_g128.csv','holdout/awq_g128.csv'] for r in rows(p)}
one=[r for r in gold if r['tag'].startswith('id')]
print('single',len(one),sum(r['token']==bf[r['id']] for r in one))
if not Path("rescuebench.log").exists():quit()
lines=Path("rescuebench.log").read_text(errors='replace').splitlines()
test=[l.split()[1:] for l in lines if l.startswith("SEQ ")]
runs=[list(map(int,l.split()[1:])) for l in lines if l.startswith("AUTO ")]
assert len(test)==len(gold)==189
bad=[];matches=0
with (d/'board.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow('tag id pos token cycles layers head matrix maxlogit hash step exact'.split())
 for a,r in zip(test,gold):
  tag=a[0]
  assert (tag,a[1],a[2])==(r['tag'],r['id'],r['pos'])
  matches+=int(a[3]==r['token'])
  ok=a[3]==r['token'] and (d/f'g_{tag}.txt').read_text()==(d/f'h_{tag}.txt').read_text() and (d/f'g_{tag}.bin').read_bytes()==(d/f'h_{tag}.bin').read_bytes()
  w.writerow(a+[int(ok)])
  if not ok:bad.append(tag)
print('token match',matches,'mismatches',len(bad),bad[:5])
print('cycles per position',[int(r[4]) for r in test[:8]])
print('runs',runs[:1])
assert len(runs)==10 and all(r[1:]==auto for r in runs)
ms=int(next(l.split()[1] for l in lines if l.startswith("WALL ")))
print("core rate",80*110e6/sum(r[0] for r in runs),"wall",ms,80000/ms)
assert not bad


