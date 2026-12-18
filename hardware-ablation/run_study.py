from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import shutil
import subprocess
import sys

from build_variants import BUILD, ROOT, VARIANTS

TOOLS = Path('C:/intelFPGA_lite/20.1')
VSIM = TOOLS / 'modelsim_ase/win32aloem/vsim.exe'
QUARTUS = TOOLS / 'quartus/bin64/quartus_sh.exe'


def run(name, mode):
    folder = BUILD / name
    log = ROOT / 'logs' / f'{name}-{mode}.log'
    flags = os.environ.copy()
    flags.pop('TINYGPT_FULL', None)
    if mode == 'fit':
        cmd = [QUARTUS, '--flow', 'compile', 'tinygpt_de1']
    else:
        sim = folder / ('sim-' + mode)
        sim.mkdir(exist_ok=True)
        for name_in_project in ('rtl', 'inference_rom'):
            shutil.copytree(folder / name_in_project, sim / name_in_project, dirs_exist_ok=True)
        shutil.copy2(folder / 'profile.do', sim)
        folder = sim
        cmd = [VSIM, '-c', '-l', folder / f'{mode}.transcript', '-do', 'profile.do']
        if mode == 'full':
            flags['TINYGPT_FULL'] = '1'
    with log.open('w', encoding='utf-8') as sink:
        result = subprocess.run(cmd, cwd=folder, env=flags, stdout=sink, stderr=subprocess.STDOUT)
    print(name, mode, result.returncode, flush=True)
    return result.returncode


if __name__ == '__main__':
    mode = sys.argv[1]
    assert mode in ('profile', 'fit', 'full')
    names = sys.argv[2:] or VARIANTS
    (ROOT / 'logs').mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=2 if mode == 'fit' else 3) as pool:
        codes = list(pool.map(lambda name: run(name, mode), names))
    sys.exit(any(codes))
