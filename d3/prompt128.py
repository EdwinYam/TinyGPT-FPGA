from seqtoken import encode,decode
import pathlib,subprocess,sys,os
os.chdir(pathlib.Path(__file__).parent)
prompt=sys.argv[1] if len(sys.argv)>1 else "Hello"
if not prompt.isascii() or not prompt.strip() or prompt.strip()!=prompt or '  ' in prompt:
 raise ValueError('Use plain English without extra spaces')
ids=encode(prompt)
if decode(ids)!=prompt or not 1<=len(ids)<=128:raise ValueError("Use 1 to 128 tokens")
count=int(sys.argv[2]) if len(sys.argv)>2 else 129-len(ids)
if not 1<=count<=129-len(ids):raise ValueError("Input plus generated length must be <=129")
pathlib.Path('kv128/prompt.ids').write_text(str(count)+'\n'+' '.join(map(str,ids)))
exe='C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin/system-console.exe'
with open('kv128/prompt.log','w') as f:
 subprocess.run([exe,'--script=prompt128.tcl'],stdout=f,stderr=subprocess.STDOUT,check=True)
tokens=next(line.split()[1:] for line in pathlib.Path('kv128/prompt.log').read_text(errors='replace').splitlines() if line.startswith('GENERATED '))
print(ids,'->',tokens)
print(decode(ids+list(map(int,tokens))))

