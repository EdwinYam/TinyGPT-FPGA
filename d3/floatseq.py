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
import sys
variant=sys.argv[1]
data=np.memmap('seq8.bin',dtype='u1',mode='r')
meta16=data[:25*65536].view('<i4').reshape(25,-1)/65536.
ptr=25*65536
clipped=np.zeros(3,dtype=int)
def mat(x,n,key,offset):
 global ptr
 wide=key in ('v','o')
 m=x.shape[-1]
 length=n*m//1024*544*(2 if wide else 1)
 block=data[ptr:ptr+length].reshape(-1,544)
 ptr+=length
 if (key in ('up','gate','down') and (variant==key or (variant=='m22' and l==21) or (variant=='m3' and l==2))) or variant=='bfkv' or (variant=='qk' and key in ['q','k']) or (variant=='mlp' and key in ['up','gate','down']) or (variant=='head' and key=='head') or (variant=='attention' and key in ['q','k','v','o']):
  w=embed if key=='head' else read(pre+('self_attn.' if key in ('q','k','v','o') else 'mlp.')+key+'_proj.weight')
  return x@w.T
 inp=(x*meta16[l if key!='head' else 24,offset:offset+m]).astype('f4')
 def mul(b):
  sc=b[:,:32].copy().view('<u4').reshape(-1,1)
  z=(sc>>27).astype('f4')
  sc=(sc&0x7ffffff).astype('f4')/16777216.
  a=b[:,32:].copy().reshape(-1,64)
  w=(np.stack([a&15,a>>4],axis=-1).reshape(-1,128).astype('f4')-z)*sc
  if wide:w=w[::2]+w[1::2]
  return inp@w.reshape(-1,m).T
 return np.concatenate([mul(block[i:i+7168]) for i in range(0,len(block),7168)],axis=1)
def kv(x,i):
 frac=4096 if i==2 else 1024
 clipped[i]+=np.sum(abs(x)>=131072/frac)
 return np.clip(np.floor(x*frac),-131072,131071)/frac if variant in ['kv','bfkv'] else x
for l in range(24):
 pre=f'model.layers.{l}.'
 def project(x,k):
  return mat(x,4864 if k in ('mlp.gate','mlp.up') else 896,k.split('.')[-1],{'self_attn.o':896,'mlp.gate':2688,'mlp.up':1792,'mlp.down':3584}[k])
 def heads(k):
  return (mat(h,896 if k=='q' else 128,k,0)+read(pre+'self_attn.'+k+'_proj.bias')).reshape(len(ids),-1,64)
 h=norm(x,'input_layernorm')
 q=rotate(kv(heads('q'),0));k=np.repeat(rotate(kv(heads('k'),1)),7,axis=1);v=np.repeat(kv(heads('v'),2),7,axis=1)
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
z=mat(norm(x,'norm'),151936,'head',896);assert ptr==len(data)
z-=z.max(1,keepdims=True)
loss=np.log(np.exp(z).sum(1))-z[np.arange(len(ids)),targets]
with (d/('float_'+variant+'.csv')).open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['tag','id','pos','token','target','nll']);w.writerows(zip(tags,ids,pos,z.argmax(1),targets,loss))
print(variant,np.exp(loss.mean()),clipped)


