import csv
import re
from statistics import mean, median
from build_variants import ROOT
from summarize import fit_metrics, PROFILE_FIELDS
import sys

BASE = 'rowpipe_baseline'
EXP = 'combined32_crossrow'


def load(name):
    result = {}
    log = (ROOT/'logs'/f'{name}-full.log').read_text()
    assert log.count('# PASS profile=') == 32
    for line in log.splitlines():
        if line.startswith('# PROFILE,'):
            values = line[10:].rsplit(',', len(PROFILE_FIELDS)-1)
            fields = dict(zip(PROFILE_FIELDS, values, strict=True))
            prompt = fields.pop('prompt')
            fields = {k: int(v) for k,v in fields.items()}
            key = prompt, fields['profile']
            assert key not in result and len(prompt) == fields['prompt_length']
            assert fields['total_cycles'] == fields['first_cycles'] + fields['decode_cycles']
            result[key] = fields
    assert len(result) == 32
    return result


def main():
    a,b = load(BASE),load(EXP)
    assert a.keys() == b.keys()
    results = []
    for (prompt, profile), old in a.items():
        new = b[prompt, profile]
        phases = ('qkv','project','up','down','logits')
        old_gemv, new_gemv = (sum(p[k] for k in phases) for p in (old,new))
        assert old['total_cycles'] - new['total_cycles'] == old_gemv - new_gemv
        for field in ('embedding', 'norm', 'quantize', 'gelu', 'score', 'exp', 'value', 'divide', 'emit'):
            assert old[field] == new[field], (prompt, profile, field)
        for field in PROFILE_FIELDS:
            if field.endswith('_tiles'):
                assert old[field] == new[field]
        row = dict(prompt=prompt, profile=profile, prompt_length=len(prompt))
        for tag, profile_row, gemv in (('base',old,old_gemv),('crossrow',new,new_gemv)):
            row[tag+'_gemv_cycles'] = gemv
            row[tag+'_first_cycles'] = profile_row['first_cycles']
            row[tag+'_decode_cycles_per_token'] = round(profile_row['decode_cycles']/23,3)
            row[tag+'_total_cycles'] = profile_row['total_cycles']
            row[tag+'_total_ms_50mhz'] = round(profile_row['total_cycles']/50_000,6)
        row['saved_cycles_pct'] = round(100*(1-new['total_cycles']/old['total_cycles']),3)
        results.append(row)
    with (ROOT/'crossrow-results.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    sample = [x for x in results if x['profile']==0 and (x['prompt']=='Once' or x['prompt_length']==16)]
    for x in sample:
        print(x)
    changes=[x['saved_cycles_pct'] for x in results]
    print(f'32 matched cases: mean {mean(changes):.3f}%, range {min(changes):.3f}–{max(changes):.3f}%')
    if '--sim-only' in sys.argv:
        return
    old_fit,new_fit=fit_metrics('combined32'),fit_metrics(EXP)
    print(old_fit,new_fit)
    report = '# Cross-row GEMV scheduling\n\n'
    report += ('The baseline and candidate use the same 32 MAC lanes, ROM images, arithmetic, '
               'and 50 MHz constraint. All 32 requests matched the fixed-point golden outputs in both '
               'ModelSim runs. The cycle savings all occurred in GEMV, with the same number of issued tiles.\n\n')
    report += '| Prompt | Version | First cycles | Subsequent cycles/token | Total cycles | Total ms at 50 MHz |\n|---|---|---:|---:|---:|---:|\n'
    for x in sample:
        for tag in ('base','crossrow'):
            report += (f"| {x['prompt']} | {tag} | {x[tag+'_first_cycles']:,} | "
                       f"{x[tag+'_decode_cycles_per_token']:,.2f} | {x[tag+'_total_cycles']:,} | "
                       f"{x[tag+'_total_ms_50mhz']:.3f} |\n")
    report += f'\nTotal cycle reduction across 32 requests: {min(changes):.1f}–{max(changes):.1f}% (mean {mean(changes):.1f}%).\n\n'
    report += '| Version | ALM | DSP | M10K | Worst setup / hold at 50 MHz |\n|---|---:|---:|---:|---:|\n'
    for label, f in (('base',old_fit),('crossrow',new_fit)):
        report += f"| {label} | {f['alm']:,} | {f['dsp']} | {f['m10k']} | {f['worst_setup_slack_ns']:+.3f} / {f['worst_hold_slack_ns']:+.3f} ns |\n"
    report += '\nFive alternating ModelSim repeats of standard-profile Once:\n\n'
    for name, label in ((BASE,'32-lane stack'),(EXP,'Cross-row GEMV')):
        repeats = []
        for i in range(1,6):
            log = (ROOT/'logs'/f'{name}-repeat-{i}.log').read_text()
            repeats.append(int(re.search(r'^# PROFILE,Once,0,4,(\d+),',log,re.M)[1]))
        report += f'- {label}: median {median(repeats):,} cycles, range {min(repeats):,}–{max(repeats):,}.\n'
    board = ROOT/'crossrow-board'/'logs'/f'{EXP}-board-readback.log'
    if board.exists() and 'PASS 32 FPGA cycle counts matched ModelSim' in board.read_text():
        report += f'\nThe DE1-SoC matched all 32 end-to-end core cycle counts and all 768 output bytes. [JTAG evidence](crossrow-board/logs/{board.name})\n'
    else:
        report += '\nNo candidate board cycle result was recorded.\n'
    report += '\nFirst-character and per-token timing are RTL measurements. The JTAG probe reports total core cycles. All times exclude manual prompt entry and display playback.\n'
    report += '\n[All 32 comparisons](crossrow-results.csv) · [Baseline transcript](logs/rowpipe_baseline-full.log) · [Candidate transcript](logs/combined32_crossrow-full.log)\n'
    report += '\n[Variant builder](build_crossrow.py) · [Test and synthesis runner](run_study.py) · [Alternating repeats](repeat_crossrow.py)\n'
    (ROOT/'CROSSROW.md').write_text(report,encoding='utf-8')


if __name__=='__main__':
    main()
