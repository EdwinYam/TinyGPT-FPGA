"""Explicit, timing-gated JTAG readback using the existing Lab 4 probe protocol."""
import re
import subprocess
import time

from build_variants import SOURCE
from run_stacked_board import QUARTUS_BIN, call

REVISION = 'tinygpt_de1'
RESTORE = SOURCE/'inference_output/tinygpt_de1_lab4_prompt24_verified.sof'


def detected():
    result = subprocess.run([QUARTUS_BIN/'jtagconfig.exe'], text=True, capture_output=True)
    text = result.stdout + result.stderr
    cables = re.findall(r'(?m)^\d+\)\s+(DE-SoC \[USB-\d+\])\s*$', text)
    if len(cables)!=1 or not re.search(r'(?m)^\s+02D120DD\s',text):
        raise RuntimeError(f'Expected one DE1-SoC with the Cyclone V FPGA on JTAG: {text.strip()}')
    return cables[0]


def parse_board(text):
    result={}
    for profile,prompt,cycles in re.findall(r'^CYCLE,([01]),([a-f0-9]+),(\d+)\s*$',text,re.M):
        key=(bytes.fromhex(prompt).decode('ascii'),int(profile))
        if key in result:
            raise ValueError(f'Duplicate board result {key}')
        result[key]=int(cycles)
    return result


def run_board(out, runs, status):
    cable=detected()
    from evaluate import HERE, digest
    if digest(RESTORE) != 'e058095c96508bfd51a8921a5cdb683186e159091fe906c275f2a2e762b277de':
        raise ValueError('The previously verified Lab 4 restoration bitstream hash differs')
    lock=HERE/'.jtag.lock'
    logs=out/'logs'/'board'
    logs.mkdir()
    tcl=out/'readback.tcl'
    source=(SOURCE/'read_board_inference.tcl').read_text()
    anchor='        incr run_count\n'
    assert source.count(anchor)==1
    source=source.replace('set hardware {DE-SoC [USB-1]}','set hardware {'+cable+'}')
    tcl.write_text(source.replace(anchor,anchor+'        puts "CYCLE,$profile,$prompt,$cycles"\n'),encoding='ascii')

    def call_checked(exe,args,role,operation,cwd):
        log=logs/f'{role}-{operation}.log'
        if call(exe,args,cwd,log):
            raise RuntimeError(f'{role} {operation} failed; see {log}')
        return log.read_text(errors='replace')

    def program(role,sof,cwd):
        args = ['-c',cable,'-m','jtag','-o',f'p;{sof}@2']
        for attempt in range(4):
            try:
                call_checked('quartus_pgm.exe',args,role,'program',cwd)
                return
            except RuntimeError:
                log = logs/f'{role}-program.log'
                if role != 'restore' or attempt == 3 or 'Error (209042)' not in log.read_text(errors='replace'):
                    raise
                log.rename(logs/f'restore-busy-{attempt+1}.log')
                time.sleep(5 * (attempt+1))

    with lock.open('x',encoding='utf-8') as stream:
        stream.write(str(out)+'\n')
    try:
        try:
            for role in ('baseline','candidate'):
                cwd=out/role
                program(role,cwd/'inference_output'/f'{REVISION}.sof',cwd)
                observed=call_checked('quartus_stp.exe',['-t',tcl],role,'readback',cwd)
                expected={(r['prompt'],r['profile']):r['total_cycles'] for r in runs[role][0].values()}
                actual=parse_board(observed)
                if 'PASS 32 FPGA continuations matched' not in observed or actual!=expected:
                    raise ValueError(f'{role}: board output or cycle mismatch; see {logs}')
                status[f'board_{role}']='32 correct outputs and 32 matching total cycle counts'
        finally:
            status['restore']='failed or unverified'
            program('restore',RESTORE,SOURCE)
            observed=call_checked('quartus_stp.exe',['-t',tcl,'Once','0'],'restore','readback',SOURCE)
            if 'PASS 1 FPGA continuations matched' not in observed or parse_board(observed)!={('Once',0):191667}:
                raise RuntimeError(f'Lab 4 restore readback differs; see {logs}')
            status['restore']='Lab 4 reference verified, Once = 191667 cycles'
    finally:
        lock.unlink()
    status['board']='pass'
