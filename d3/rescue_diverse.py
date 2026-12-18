from seqtoken import decode
from pathlib import Path
import csv
lines=Path('rescue/diverse.log').read_text(errors='replace').splitlines()
v=[list(map(int,l.split()[1:])) for l in lines if l.startswith('VAR ')]
ref={int(r['id']):int(r['token']) for r in csv.DictReader(open('rescue/board.csv')) if r['tag'].startswith('id')}
assert len(v)==len(set(r[0] for r in v))==16
assert all(n==len(ids)==8 and ref[i]==ids[0] for i,n,cycles,*ids in v)
ms=int(next(l.split()[1] for l in lines if l.startswith('WALL ')))
with open('rescue/diverse.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['input_id','cycles','generated_ids','text'])
 for i,n,cy,*ids in v:w.writerow([i,cy,' '.join(map(str,ids)),decode([i]+ids)])
print('wall rate',128000/ms,'core',128*110e6/sum(r[2] for r in v))

