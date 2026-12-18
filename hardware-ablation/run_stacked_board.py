import re
import subprocess
import sys

from build_variants import BUILD, ROOT, SOURCE
from run_study import TOOLS
from summarize import fit_metrics

QUARTUS_BIN = TOOLS / 'quartus/bin64'
CABLE = 'DE-SoC [USB-1]'
BASELINE = SOURCE / 'inference_output/tinygpt_de1_lab4_prompt24_verified.sof'
VARIANTS = ('combined16', 'combined32', 'combined64', 'combined128')


def call(executable, args, cwd, evidence):
    with evidence.open('w', encoding='utf-8') as log:
        return subprocess.run([QUARTUS_BIN / executable, *args], cwd=cwd,
                              stdout=log, stderr=subprocess.STDOUT).returncode


def program(name, bitstream, cwd):
    log = ROOT / 'logs' / f'{name}-board-program.log'
    rc = call('quartus_pgm.exe', ['-c', CABLE, '-m', 'jtag', '-o', f'p;{bitstream}@2'], cwd, log)
    if rc:
        raise RuntimeError(f'{name} FPGA programming failed. See {log}')


def verify(name, cwd, vectors):
    log = ROOT / 'logs' / f'{name}-board-readback.log'
    rc = call('quartus_stp.exe', ['-t', vectors], cwd, log)
    if rc:
        raise RuntimeError(f'{name} JTAG readback failed. See {log}')
    data = log.read_text(errors='replace')
    matches = re.findall(r'^CYCLE,(\d),([a-f0-9]+),(\d+)\s*$', data, flags=re.M)
    observed = {(bytes.fromhex(hex_prompt).decode('ascii'), profile): int(cycles)
                for profile, hex_prompt, cycles in matches}
    if len(matches) != 32 or len(observed) != 32:
        raise ValueError(f'{name}: missing or duplicate JTAG runs')
    sim_name = 'baseline' if name == 'baseline-before' else name
    sim_data = (ROOT / 'logs' / f'{sim_name}-full.log').read_text(errors='replace')
    expected = {}
    for match in re.finditer(r'^# PROFILE,(.*?),([01]),(\d+),(\d+),', sim_data, re.M):
        prompt, profile, length, cycles = match.groups()
        if len(prompt) != int(length):
            raise ValueError(f'{name}: invalid prompt length in ModelSim log: {prompt!r}')
        expected[prompt, profile] = int(cycles)
    if len(expected) != 32:
        raise ValueError(f'{name}: expected 32 unique ModelSim runs, got {len(expected)}')
    if observed != expected:
        differences = {key: (cycles, expected.get(key)) for key, cycles in observed.items()
                       if expected.get(key) != cycles}
        raise ValueError(f'{name}: hardware and simulated cycles differ: {differences}')
    with log.open('a', encoding='utf-8') as stream:
        stream.write('PASS 32 FPGA cycle counts matched ModelSim\n')
    print(f'{name}: 32 continuations and cycle counts agree with RTL simulation', flush=True)


def main(names, skip_initial=False):
    methods = {}
    for name in names:
        if name not in VARIANTS:
            raise ValueError(f'Unknown variant: {name}')
        metrics = fit_metrics(name)
        if metrics['clock50_pass']:
            methods[name] = BUILD / name
        else:
            print(f'Skipping {name}: 50 MHz timing did not pass', flush=True)
    if not methods:
        raise ValueError('No eligible variant for the board')

    vectors = ROOT / 'read_board_cycles.tcl'
    original = (SOURCE / 'read_board_inference.tcl').read_text()
    anchor = '        incr run_count\n'
    assert original.count(anchor) == 1
    vectors.write_text(original.replace(anchor, anchor + '        puts "CYCLE,$profile,$prompt,$cycles"\n'),
                       encoding='ascii')

    try:
        if not skip_initial:
            program('baseline-before', BASELINE, SOURCE)
            verify('baseline-before', SOURCE, vectors)
        for name, folder in methods.items():
            program(name, folder / 'inference_output/tinygpt_de1.sof', folder)
            verify(name, folder, vectors)
    finally:
        program('baseline-restored', BASELINE, SOURCE)
        smoke = ROOT / 'logs/baseline-restored-board-readback.log'
        rc = call('quartus_stp.exe', ['-t', vectors, 'Once', '0'], SOURCE, smoke)
        if rc or 'CYCLE,0,4f6e6365,191667' not in smoke.read_text(errors='replace'):
            raise RuntimeError(f'Baseline restore readback did not match. See {smoke}')
        print('Lab 4 baseline restored and verified via JTAG', flush=True)


if __name__ == '__main__':
    args = sys.argv[1:]
    if args == ['--baseline-only']:
        vectors = ROOT / 'read_board_cycles.tcl'
        source = (SOURCE / 'read_board_inference.tcl').read_text()
        anchor = '        incr run_count\n'
        assert source.count(anchor) == 1
        vectors.write_text(source.replace(anchor, anchor + '        puts "CYCLE,$profile,$prompt,$cycles"\n'),
                           encoding='ascii')
        program('baseline-before', BASELINE, SOURCE)
        verify('baseline-before', SOURCE, vectors)
    else:
        main([name for name in args if name != '--skip-initial'] or VARIANTS,
             skip_initial='--skip-initial' in args)
