import csv,numpy as np,pathlib
out=pathlib.Path('official')
def rows(p):return list(csv.DictReader(open(p)))
results=[]
for tag,base in [('24',pathlib.Path('.')),('64',pathlib.Path('holdout'))]:
 items=rows(base/'awq_g128.csv')
 bf=np.fromfile(base/'bf.logits',dtype='<f4').reshape(-1,151936)
 with open(out/f'fixed_{tag}.csv','w',newline='') as f:
  w=csv.writer(f);w.writerow(['id','bf16','pred','rank','cosine','kl'])
  for item,v in zip(items,bf,strict=True):
   x=v.astype('f8');y=np.fromfile(out/('scores_'+item['id']+'.bin'),dtype='<i4')/65536.
   i=x.argmax();j=y.argmax();assert i==int(item['bf16'])
   c=(x*y).sum()/np.linalg.norm(x)/np.linalg.norm(y)
   x-=x.max();y-=y.max()
   p=np.exp(x);kl=((x-y)*p).sum()/p.sum()+np.log(np.exp(y).sum()/p.sum())
   w.writerow([item['id'],i,j,1+(y>y[i]).sum(),c,kl])
for key in ['BF16_A16','BF16_A8','GPTQ-Int4_A16','GPTQ-Int4_A8','AWQ_A16','AWQ_A8','AWQ_A16_H4','AWQ_I16_H4','fixed','AWQ_early','AWQ_late','AWQ_only22','AWQ_except22','AWQ_v','AWQ_o','AWQ_gate','AWQ_up','AWQ_down']:
 if not (out/f'{key}_64.csv').exists():continue
 a,b=[rows(out/f'{key}_{t}.csv') for t in ['24','64']]
 assert len(a)==24 and len(b)==64
 hit=lambda v:sum(i['bf16']==i['pred'] for i in v)
 results.append([key,hit(a),hit(b),hit(a+b),sum(int(i['rank'])<=5 for i in a+b),round(np.mean([float(i['kl']) for i in a+b]),5)])
with open(out/'results.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['variant','hit24','hit64','hit88','top5_88','mean_KL']);w.writerows(results)
