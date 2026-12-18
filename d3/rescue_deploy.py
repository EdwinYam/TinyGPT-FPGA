from pathlib import Path
import sys,numpy as np,hashlib
r=Path('rescue')
name=sys.argv[1]
assert name in ('cal','out','gptq','outgptq','full','hybrid')
p=Path('D:/Qwen535/mlp')/(name+'.bin')
data=p.read_bytes()
assert len(data)==256361984
(r/'winner.txt').write_text(name+' '+hashlib.sha256(data).hexdigest()+'\n')
s=0
with (r/'model.sum').open('w') as f:
 for i in range(0,len(data),4194304):
  s=(s+int(np.frombuffer(data[i:i+4194304],'<u4').sum()))&0xffffffff
  f.write(f'{s:08X}\n')
def patch(src,dst,pairs):
 t=Path(src).read_text()
 for a,b in pairs:t=t.replace(a,b)
 Path(dst).write_text(t)
for k in ['send','check']:
 patch(k+'fast8.tcl',k+'rescue.tcl',[('fast8.bin',p.as_posix()),('fast8.sum','rescue/model.sum'),('38904256','2585600 4832768 7079936 38904256')])
patch('loadfast8.ps1','loadrescue.ps1',[('sendfast8','sendrescue')])
patch('fasttest.ps1','rescuetest.ps1',[('checkfast8','checkrescue'),('fastbench','rescuebench'),('fast8-before','rescue-before')])
patch('fastbench.tcl','rescuebench.tcl',[('fast/','rescue/')])
patch('fastmetrics.py','rescuemetrics.py',[('fastbench','rescuebench'),('Path("fast")','Path("rescue")')])
