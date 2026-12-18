"""Regenerate a per-trial table from raw JTAG snapshots. No board access."""
import csv, re, sys
from pathlib import Path
out=Path(sys.argv[1])
raw=(out/'measure.log').read_text()
samples=re.findall(r'RESULT,(\d),(?:[a-fA-F0-9]{32})?([a-fA-F0-9]{64})',raw)
assert [n for n,_ in samples]==list('01234')
modes=['write1024','read1024','read128','read32','write128_read128']
with (out/'bandwidth.csv').open('w',newline='') as f:
 writer=csv.writer(f)
 writer.writerow(['run','mode','payload_bytes','cycles_100MHz','MB_per_s','checked_words_per_run','errors_per_run'])
 for n,h in samples:
  flags,errors,checked,*counts=[int(h[i:i+8],16) for i in range(0,64,8)]
  assert flags==0xbeef0006+16*(int(n)%2)
  assert checked==8192*(512+64+16+64) and errors==0
  for mode,size,c in zip(modes,[1024,1024,128,32,256],counts):
   assert c==8192*(size//2+(44 if mode==modes[-1] else 22))
   b=size*8192
   writer.writerow([n,mode,b,c,round(100*b/c,6),checked,errors])
print((out/'bandwidth.csv').read_text().splitlines()[1:6])

