import csv,pathlib
d=pathlib.Path('official')
ref={r['id']:r for t in [24,64] for r in csv.DictReader(open(d/f'fixed_{t}.csv'))}
lines=[l.split() for l in open('off16bench.log') if l.startswith('GEN ')]
assert len(lines)==len(ref)==88 and set(r[1] for r in lines)==set(ref)
with open(d/'hardware.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['id','bf16','pred','cycles','layers','head_start','mat','load','logit','hash','step'])
 for _,i,p,*rest in lines:
  assert ref[i]['pred']==p
  assert (d/f'hw_{i}.txt').read_text()==(d/f'gold_{i}.txt').read_text()
  assert (d/f'hw_{i}.bin').read_bytes()==(d/f'final_{i}.bin').read_bytes()
  w.writerow([i,ref[i]['bf16'],p,*rest])
a=[int(r[3])/100000 for r in lines]
print(len(a),min(a),sum(a)/len(a),max(a),1000*len(a)/sum(a))
print('layer,head start,mat,load ms',[sum(int(r[j]) for r in lines)/len(a)/100000 for j in range(4,8)])
