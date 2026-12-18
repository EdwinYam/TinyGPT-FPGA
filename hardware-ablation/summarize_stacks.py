import csv
from pathlib import Path
import re

from build_variants import ROOT
from summarize import fit_metrics, records, PROFILE_FIELDS, TOKEN_FIELDS

NAMES = ('baseline', 'combined16', 'combined32', 'combined64', 'combined128')


def board_status(name):
    log = ROOT / 'logs' / f'{name}-board-readback.log'
    if not log.exists():
        return 'Pending or not run', None
    text = log.read_text(errors='replace')
    if not re.search(r'^PASS 32 FPGA continuations', text, re.M):
        return 'Incomplete', None
    hit = re.search(r'^CYCLE,0,4f6e6365,(\d+)\s*$', text, re.M)
    return '32 continuations passed', int(hit[1]) if hit else None


def main():
    data = []
    for name in NAMES:
        rows = records(name, 'PROFILE', PROFILE_FIELDS)
        tokens = records(name, 'TOKEN', TOKEN_FIELDS)
        assert len(rows) == 6 and len(tokens) == 144
        fit = fit_metrics(name)
        board_name = 'baseline-before' if name == 'baseline' else name
        status, board_cycles = board_status(board_name)
        program_log = ROOT / 'logs/baseline-before-board-program.log'
        if status == 'Pending or not run':
            if not fit['clock50_pass']:
                status = 'Skipped: 50 MHz setup/hold failed'
            elif program_log.exists() and 'cable not detected' in program_log.read_text(errors='replace'):
                status = 'Blocked: JTAG cable unavailable'
        for row in rows:
            series = [t for t in tokens if (t['prompt'], t['profile']) == (row['prompt'], row['profile'])]
            assert len(series) == 24 and sum(t['cycles'] for t in series) == row['total_cycles']
            assert series[0]['cycles'] == row['first_cycles']
            data.append(dict(variant=name, **row, mean_decode_cycles_per_token=row['decode_cycles']/23,
                             total_ms_50mhz=row['total_cycles']/50_000, first_ms_50mhz=row['first_cycles']/50_000,
                             board_status=status,
                             board_cycles=board_cycles if row['prompt']=='Once' and row['profile']==0 else None,
                             **fit))
    with (ROOT / 'stacked-summary.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)

    text = """# Stacked TinyGPT optimizations

The four stacked variants overlap GEMV weight reads with MAC issue, overlap attention KV reads with both dot-product and weighted-value accumulation, and perform two divider iterations per clock. The MAC pipeline register from the ablation is excluded because it added latency at the fixed 50 MHz board clock. The 64- and 128-lane variants zero-pad weights for the 32-element projections and use full tiles for the 128-element FFN down projection.

## ModelSim and post-fit results

All build variants use the same fixed-point references. Full regression checks 32 prompts across two model profiles per configuration. The table uses standard-profile Once. Timing is the worst reported CLOCK_50 setup/hold slack.

| Configuration | First cycles | Mean decode cycles/token | Total cycles | ms at 50 MHz | ALMs | DSP blocks | M10Ks | Setup/hold ns | Fmax MHz (slow 85 C) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
"""
    once = {r['variant']: r for r in data if r['prompt'] == 'Once' and r['profile'] == 0}
    for name, row in once.items():
        text += (f"| {name} | {row['first_cycles']:,} | {row['mean_decode_cycles_per_token']:,.0f} | "
                 f"{row['total_cycles']:,} | {row['total_ms_50mhz']:.3f} | {row['alm']:,} | "
                 f"{row['dsp']} | {row['m10k']} | {row['worst_setup_slack_ns']:+.3f} / "
                 f"{row['worst_hold_slack_ns']:+.3f} | {row['fmax_slow_85c_mhz']:.2f} |\n")
    text += """
For a 16-character prompt, the 32-lane stack reduced total latency from 240,447 to 150,831 cycles (3.017 ms at 50 MHz). The 32-lane stack is the fastest configuration that met the fixed board clock. The 64- and 128-lane latencies shown at 50 MHz are cycle-to-time conversions for comparison. Both failed 50 MHz setup timing.

## Diminishing returns beyond 32 lanes

With full per-row weight prefetch, the feed-forward down projection uses 4, 2, then 1 tile per row at 32, 64, and 128 lanes. The 32-element projections all need one tile at those widths. For 32 down-projection rows per generated token and 24 tokens, the 32-to-64 step saves 1,536 cycles and the 64-to-128 step saves 768 cycles. Simulated cycles are included even for any configuration that does not meet 50 MHz timing.

## Board readback

The original 16-lane design passed 32 on-board checks in the Lab 4 submission. The table reports this session's JTAG evidence. When executed, the harness checks actual final FPGA cycle counters as well as output bytes. The probe exposes final request cycles, so first-character and per-token cycle measurements in this report come from ModelSim.
 
| Configuration | Board status | Once cycles |
|---|---|---:|
"""
    for name, row in once.items():
        value = f"{row['board_cycles']:,}" if row['board_cycles'] is not None else '—'
        text += f"| {name} | {row['board_status']} | {value} |\n"
    text += """
## Reproduction

Run the following commands in this folder with Python 3.10 or later and the Intel FPGA Lite 20.1 installation.

1. Generate the independent builds using `python build_variants.py`.
2. Run `python run_study.py profile combined16 combined32 combined64 combined128`.
3. Run `python run_study.py full combined16 combined32 combined64 combined128`.
4. Run `python run_study.py fit combined16 combined32 combined64 combined128`.
5. For a board run, `python run_stacked_board.py` temporarily loads each variant that meets 50 MHz timing and restores the verified Lab 4 baseline. Run it only when the connected board is available for volatile reconfiguration.
6. Run `python summarize_stacks.py` to export the table and [CSV](stacked-summary.csv).
""".replace('\\`', '`')
    (ROOT / 'STACKED.md').write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
