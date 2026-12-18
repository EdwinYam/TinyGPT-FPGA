import numpy as np, json, pathlib, csv
def model(path):
 f=open(path,'rb')
 n=int.from_bytes(f.read(8),'little')
 ts=json.loads(f.read(n))
 def read(k):
  t=ts[k]
  typ=t['dtype']
  v=np.memmap(path,dtype={'I32':'<u4','BF16':'<u2','F16':'<f2'}[typ],mode='r',offset=n+8+t['data_offsets'][0],shape=tuple(t['shape']))
  if typ=='BF16':return (v.astype('u4')<<16).view('f4')
  return v
 return read
base=model('../qwen_fpga/model.safetensors')
for name in ['GPTQ-Int4','AWQ']:
 read=model('D:/Qwen535/'+name+'.safetensors')
 aw=name=='AWQ'
 def unpack(v):
  a=(v[...,None]>>np.arange(0,32,4,dtype='u4'))&15
  return (a[...,np.argsort([0,2,4,6,1,3,5,7])] if aw else a).reshape(v.shape[0],-1).astype('f4')
 def mat(k):
  s=read(k+'.scales').astype('f4')
  z=unpack(read(k+'.qzeros'))+int(not aw)
  w=read(k+'.qweight')
  u=unpack(w) if aw else unpack(w.T).T
  return ((u.reshape(len(z),128,-1)-z[:,None,:])*s[:,None,:]).reshape(u.shape)
 def norm(x,k):
  return x/np.sqrt((x*x).mean(-1,keepdims=True)+1.e-6)*read(k+'.weight')
 ids=[9707,785,13048,3838,12522]
 x=read('model.embed_tokens.weight')[ids].astype('f4')
 bf=base('model.embed_tokens.weight')
 print(name,'embedding max error',max(np.abs(bf[i:i+2048]-read('model.embed_tokens.weight')[i:i+2048]).max() for i in range(0,len(bf),2048)))
 if aw:print('head vs embedding identical',np.array_equal(read('lm_head.weight'),read('model.embed_tokens.weight')))
 def dot(a,k):return a.astype('f2').astype('f4')@mat(p+k+'_proj')
 for l in range(24):
  p=f'model.layers.{l}.'
  h=norm(x,p+'input_layernorm')
  v=dot(h,'self_attn.v')+read(p+'self_attn.v_proj.bias')
  x+=dot(np.repeat(v.reshape(-1,2,64),7,axis=1).reshape(-1,896),'self_attn.o')
  h=norm(x,p+'post_attention_layernorm')
  g=dot(h,'mlp.gate')
  x+=dot(g/(1+np.exp(-g))*dot(h,'mlp.up'),'mlp.down')
 y=norm(x,'model.norm')@read('lm_head.weight' if aw else 'model.embed_tokens.weight').astype('f4').T
 pred=y.argmax(1)
 exp=[int(r['pred']) for r in csv.DictReader(open('official/'+name+'_A16_24.csv'))][:5]
 print('numpy',pred,'C#',exp)
 assert list(pred)==exp

