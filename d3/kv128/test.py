import numpy as np
rng=np.random.default_rng(211)
raw=rng.integers(-190000,190000,size=(128,1152),dtype=np.int64)
np.savetxt('kv128/in.hex', raw.flatten()&0xffffffff,fmt='%08X')
out=[]
k=[];v=[]
for t,row in enumerate(raw):
 x=(row[:1024]>>6).reshape(16,64)
 angle=t*1e6**(-np.arange(32)/32)
 c=np.rint(np.cos(angle)*32768).astype('i8');s=np.rint(np.sin(angle)*32768).astype('i8')
 a,b=np.split(x,2,axis=-1)
 rot=np.concatenate([a*c-b*s,b*c+a*s],axis=-1)>>15
 k.append(rot[14:].repeat(7,axis=0))
 v.append((row[1024:].reshape(2,64)>>4).repeat(7,axis=0))
 if t:
  scores=(rot[:14]*np.array(k)).sum(-1)>>17
  w=np.rint(65536*np.exp(-np.minimum(scores.max(0)-scores,1023)/64)).astype('i8')
  inv=np.rint(2**24/np.clip(w.sum(0)>>8,256,2047 if t<8 else 32768)).astype('i8')
  prob=(w*inv+32768)>>16
  out.extend(((np.array(v)*prob[:,:,None]).sum(0)>>12).flatten())
np.savetxt('kv128/out.hex',np.array(out)&0xffffffff,fmt='%08X')


