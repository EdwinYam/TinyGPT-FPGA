import sys,re,hashlib,shutil,datetime
from pathlib import Path
src=Path(__file__).resolve().parent
root=src.parent
sys.path.insert(0,str(root))
from eval_board import RESTORE, SOURCE, detected, call, parse_board
build=root/'build'/sys.argv[1]
out=root/'evaluation/runs'/('sdram-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
out.mkdir()
print(out,flush=True)
for ext in ['sof','sv','sdc','qsf','qpf','sta.summary','fit.summary']:
 shutil.copy2(build/('bench.'+ext),out)
assert hashlib.sha256(RESTORE.read_bytes()).hexdigest()=='e058095c96508bfd51a8921a5cdb683186e159091fe906c275f2a2e762b277de'
cable=detected()
assert cable=='DE-SoC [USB-1]'
anchor='        incr run_count\n'
tcl=(SOURCE/'read_board_inference.tcl').read_text()
assert tcl.count(anchor)==1
(out/'restore.tcl').write_text(tcl.replace(anchor,anchor+'        puts "CYCLE,$profile,$prompt,$cycles"\n'),encoding='ascii')
def invoke(exe,args,name,cwd=out):
 log=out/(name+'.log')
 if call(exe+'.exe',args,cwd,log): raise RuntimeError(log.read_text()[-900:])
 return log.read_text()
def program(sof,name):
 invoke('quartus_pgm',['-c',cable,'-m','jtag','-o',f'p;{sof}@2'],name)
lock=root/'.jtag.lock'
with lock.open('x') as f: f.write(str(out))
try:
 try:
  program(out/'bench.sof','program')
  raw=invoke('quartus_stp',['-t',src/'read.tcl'],'measure')
 finally:
  program(RESTORE,'restore')
  check=invoke('quartus_stp',['-t',out/'restore.tcl','Once','0'],'verify',SOURCE)
  assert parse_board(check)=={('Once',0):191667} and 'PASS 1 FPGA continuations matched' in check
  print('RESTORED Once 191667')
finally: lock.unlink()
rows=re.findall(r'RESULT,(\d),(?:[a-fA-F0-9]{32})?([a-fA-F0-9]{64})',raw)
assert len(rows)==5
for n,h in rows:
 vals=[int(h[i:i+8],16) for i in range(0,64,8)]
 print(n,h,vals,flush=True)
 assert vals[:3]==[0xbeef0006+16*(int(n)%2),0,8192*(512+64+16+64)]
 print([round(100*8192*w*2/c,3) for w,c in zip([512,512,64,16,128],vals[3:])])

