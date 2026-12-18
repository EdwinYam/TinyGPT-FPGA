from pathlib import Path
from seqtoken import encode
import numpy as np
base=Path('rescue')
for name in ['cal','val']:
 rows=[encode(s)[:9] for s in (base/(name+'.txt')).read_text().splitlines()]
 (base/(name+'.ids')).write_text(''.join(' '.join(map(str,r))+'\n' for r in rows))
