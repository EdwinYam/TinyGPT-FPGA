import re
import shutil
import subprocess
from build_variants import BUILD, ROOT
from compare_crossrow import BASE, EXP
from run_study import VSIM


def run():
    names = (BASE, EXP)
    sims = {}
    for name in names:
        source = BUILD/name
        sim = source/'sim-crossrow-repeat'
        sim.mkdir(exist_ok=True)
        sims[name] = sim
        for folder in ('rtl','inference_rom'):
            shutil.copytree(source/folder,sim/folder,dirs_exist_ok=True)
        bench = sim/'rtl/tinygpt_cycle_profile_tb.sv'
        text = bench.read_text()
        marker = '        if ($test$plusargs("full")) begin'
        assert text.count(marker) == 1
        text = text.replace(marker, '        if ($test$plusargs("once")) begin\n'
                            '            run("Once", 0, 1\'b0);\n'
                            '        end else if ($test$plusargs("full")) begin')
        bench.write_text(text,encoding='ascii')
        script=(source/'profile.do').read_text().replace('{*}$test_args','+once')
        (sim/'once.do').write_text(script,encoding='ascii')

    for i in range(1,6):
        for name in names:
            log = ROOT/'logs'/f'{name}-repeat-{i}.log'
            folder=sims[name]
            with log.open('w') as sink:
                subprocess.run([VSIM,'-c','-l',folder/'run.transcript','-do','once.do'],
                               cwd=folder,stdout=sink,stderr=subprocess.STDOUT,check=True)
            text=log.read_text()
            match=re.search(r'^# PROFILE,Once,0,4,(\d+),(\d+),(\d+),',text,re.M)
            assert match and text.count('# PASS profile=') == 1
            print(i,name,*match.groups(),flush=True)


if __name__ == '__main__':
    run()
