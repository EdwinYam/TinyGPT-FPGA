from pathlib import Path
import shutil,sys
src=Path(__file__).resolve().parent
root=src.parent
n=int(sys.argv[1])
assert n in (1,2,4)
dst=root/'build'/sys.argv[2]
dst.mkdir()
for ext in ('qsf','sdc','qpf'):
    shutil.copy2(root/'mac-benchmark'/('bench.'+ext),dst)
s=(src/'template.sv').read_text().replace('parameter integer N=1',f'parameter integer N={n}')
(dst/'bench.sv').write_text(s)
