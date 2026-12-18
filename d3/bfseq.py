import numpy as np,json,csv,pathlib
d=pathlib.Path("self16")
p="../qwen_fpga/model.safetensors"
with open(p,"rb") as f:
 n=int.from_bytes(f.read(8),"little");meta=json.loads(f.read(n))
def read(k):
 t=meta[k];assert t['dtype']=='BF16'
 return (np.memmap(p,mode='r',dtype='<u2',offset=8+n+t['data_offsets'][0],shape=tuple(t['shape'])).astype('u4')<<16).view('f4')
rows=[list(map(int,line.split())) for line in (d/'tokens.txt').read_text().splitlines()]
ids=np.array([x for row in rows for x in row[:-1]])
tags=[f's{i}p{j}' for i,row in enumerate(rows) for j in range(len(row)-1)]
targets=np.array([x for row in rows for x in row[1:]])
pos=np.array([j for row in rows for j in range(len(row)-1)])
theta=pos[:,None,None]*1e6**(-np.arange(32)/32.0)
c=np.cos(theta).astype('f4');s=np.sin(theta).astype('f4')
def rotate(x):
 a,b=np.split(x,2,axis=-1)
 return np.concatenate([a*c-b*s,a*s+b*c],axis=-1)
def norm(x,k):
 return x/np.sqrt(np.mean(x*x,axis=-1,keepdims=True)+1e-6)*read(pre+k+'.weight')
embed=read("model.embed_tokens.weight")
x=embed[ids]
for l in range(24):
 pre=f'model.layers.{l}.'
 def project(x,k):
  return x@read(pre+k+'_proj.weight').T
 def heads(k):
  return (project(h,'self_attn.'+k)+read(pre+'self_attn.'+k+'_proj.bias')).reshape(len(ids),-1,64)
 h=norm(x,'input_layernorm')
 q=rotate(heads('q'));k=np.repeat(rotate(heads('k')),7,axis=1);v=np.repeat(heads('v'),7,axis=1)
 a=np.empty_like(q)
 for i,j in enumerate(pos):
  scores=(q[i]*k[i-j:i+1]).sum(-1)/8
  prob=np.exp(scores-scores.max(0));prob/=prob.sum(0)
  a[i]=(v[i-j:i+1]*prob[:,:,None]).sum(0)
 x+=project(a.reshape(len(ids),896),'self_attn.o')
 h=norm(x,'post_attention_layernorm')
 g=project(h,'mlp.gate')
 x+=project(g/(1+np.exp(-g))*project(h,'mlp.up'),'mlp.down')
pre='model.'
z=norm(x,'norm')@embed.T
z-=z.max(1,keepdims=True)
loss=np.log(np.exp(z).sum(1))-z[np.arange(len(ids)),targets]
with (d/'bfseq.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['tag','id','pos','token','target','nll']);w.writerows(zip(tags,ids,pos,z.argmax(1),targets,loss))
print('BF16',len(ids),np.exp(loss.mean()))

