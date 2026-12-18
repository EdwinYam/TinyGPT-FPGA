# Run from d3. The activation file contains only BF16 calibration data.
from pathlib import Path
import numpy as np,sys,json,shutil,time
root=Path('D:/Qwen535/mlp')
root.mkdir(exist_ok=True)
bf='../qwen_fpga/model.safetensors'
with open(bf,'rb') as f:
 n=int.from_bytes(f.read(8),'little');meta=json.loads(f.read(n))
def read(k):
 t=meta[k]
 return (np.memmap(bf,mode='r',dtype='<u2',offset=8+n+t['data_offsets'][0],shape=tuple(t['shape'])).astype('u4')<<16).view('f4')
def packscale(s):
 u=np.maximum(s*(2**24*1.),1.)
 e=np.maximum(0,np.ceil(np.log2(u/4095))).astype('i4')
 assert e.max()<=15
 mant=np.rint(u/np.exp2(e)).astype('i4')
 return ((e<<12)|mant).astype('<u2'),((mant<<e)/16777216.).astype('f4')
def quant(w,x,mode):
 rows,m=w.shape
 rms=np.sqrt(np.mean(x*x,0)+1e-14)
 importance=rms/np.median(rms)
 factor=np.clip(importance**.42,.1,16).astype('f4')
 if mode=='rtn':factor=np.ones(m,'f4')
 inv=np.rint(65536/factor).astype('<i4')
 w=(w*(65536./inv).astype('f4')).reshape(rows,-1,128).transpose(1,0,2).copy()
 a=(x*(inv/65536.).astype('f4')).reshape(len(x),-1,128).transpose(1,0,2).copy()
 hg=a.transpose(0,2,1)@a/len(a[0])
 diag=np.diagonal(hg,axis1=1,axis2=2).copy()
 peak=np.maximum(np.max(abs(w),axis=2),1.e-8)
 scale=peak/7
 if mode.startswith('out'):
  # Fit the largest-energy channel exactly when that beats absmax rounding.
  order=np.argmax(diag,1)
  top=abs(w[np.arange(len(w)),:,order])
  def cost(s):
   return np.sum((w-np.rint(w/s[:,:,None]).clip(-8,7)*s[:,:,None])**2*diag[:,None,:],axis=2)
  best=cost(scale)
  for s in [scale*.9,scale*.8, np.maximum(top/np.clip(np.rint(top/scale),1,7),scale*.63)]:
   loss=cost(s);scale=np.where(loss<best,s,scale);best=np.minimum(best,loss)
 code,scale=packscale(scale)
 if mode in ('cal','rtn','out'):
  q=np.rint(w/scale[:,:,None]).clip(-8,7).astype('i1')
 else:
  # Independent 128-column GPTQ blocks with activation order and diagonal damping.
  idx=np.argsort(-diag,axis=1)
  g=np.arange(len(w))
  h=hg[g[:,None,None],idx[:,:,None],idx[:,None,:]].astype('f8')
  ii=np.arange(128)
  h[:,ii,ii]+=.04*np.median(diag,1)[:,None]+.025*h[:,ii,ii]+1.e-10
  u=np.linalg.cholesky(np.linalg.inv(h)).transpose(0,2,1)
  u=(u/np.diagonal(u,axis1=1,axis2=2)[:,:,None]).astype('f4')
  b=np.ascontiguousarray(w[g[:,None],:,idx].transpose(1,0,2))
  q=np.empty_like(w,dtype='i1')
  for j in range(128):
   r=np.rint(b[j]/scale).clip(-8,7)
   q[g,:,idx[:,j]]=r
   err=b[j]-r*scale
   b[j+1:]-=u[:,j,j+1:].T[:,:,None]*err
 q=(q.transpose(1,0,2).reshape(-1,128)+8).astype('u1')
 block=np.empty((len(q)//16,1056),'u1')
 block[:,:32]=code.T.copy().view('u1').reshape(-1,32)
 block[:,32:]=(q[:,0::2]|(q[:,1::2]<<4)).reshape(-1,1024)
 return block.ravel(),inv
for mode in sys.argv[1:]:
 start=time.time()
 path=root/(mode+'.bin')
 shutil.copyfile('fast8.bin',path)
 img=np.memmap(path,dtype='u1',mode='r+')
 for l in range(24):
  act=np.load(f'rescue/cal{l}.npz')
  ptr=(51200+240272*l+2*(12944+1856))*32
  for key,k in [('gate',2688),('up',1792),('down',3584)]:
   x=act['down' if key=='down' else 'gate']
   block,inv=quant(read(f'model.layers.{l}.mlp.{key}_proj.weight'),x,mode)
   assert len(block)==70224*32
   img[ptr:ptr+len(block)]=block
   ptr+=len(block)
   p=l*65536+4*k
   img[p:p+inv.nbytes]=inv.view('u1')
  assert ptr==(51200+240272*(l+1))*32
  if l%4==3: print(mode,l,round(time.time()-start,1),flush=True)
 img.flush();del img

