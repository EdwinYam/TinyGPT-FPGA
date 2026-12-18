import csv

from build_variants import ROOT, VARIANTS

LABELS = dict(zip(VARIANTS, (
    'Baseline', 'GEMV prefetch (16 lanes)', '32 lanes', 'Two divider steps',
    'KV prefetch', 'Registered MAC reduction'
), strict=True))


def load(filename):
    with (ROOT / filename).open(encoding='utf-8', newline='') as source:
        return list(csv.DictReader(source))


summary = load('summary.csv')
contexts = load('decode_by_context.csv')
once = {row['variant']: row for row in summary if row['prompt'] == 'Once' and row['profile'] == '0'}
long = {row['variant']: row for row in summary if row['prompt_length'] == '16' and row['profile'] == '0'}


def v(row, key):
    return float(row[key])


def by_context(name, context):
    return next(row for row in contexts if row['variant'] == name and int(row['context']) == context)


def crossover(name):
    return min((int(row['context']) for row in contexts if row['variant'] == name
                and row['largest_cycle_group'] == 'attention'), default=None)


text = '''
# TinyGPT hardware ablation on DE1-SoC

Five independent changes were compared with the same 16-lane baseline. The model checkpoints, fixed-point operations, 24-character output length, 50 MHz constraint, board top level, compiler version and existing project assignments were held constant. Each FPGA variant was built in a separate directory with one fitter run at the project default seed.

| Variant | Change relative to baseline |
|---|---|
| Baseline | 16 lanes, a fetch and send per GEMV tile, serial divider, and separate KV fetch and add states |
| GEMV prefetch | Retain 16 lanes and issue the next synchronous weight ROM read while the current tile enters the MAC. The first tile of each row still needs a fetch |
| 32 lanes | Widen the signed INT8 MAC and tile datapath to 32 products, repack weights into 256-bit ROM words, and retain the original fetch/send schedule |
| Two divider steps | Execute two restoring division steps per clock with the same quotient truncation and output width |
| KV prefetch | Overlap synchronous KV reads with the current Q·K or weighted-V accumulation. The first read of each scan and the softmax exponent schedule are unchanged |
| Registered MAC reduction | Register the tile sum before the row accumulator and add one cycle to the row result handshake |

## Inference latency

The table uses standard-profile `Once` for the first five numeric columns and a 16-character prompt for the last column. ModelSim also measured `the` and both profiles. The profiles had identical cycle counts for each matched prompt across all six variants.

| Variant | Prompt cache cycles | First character cycles | Mean decode cycles/token | Total cycles | Total ms at 50 MHz | 16-char total cycles |
|---|---:|---:|---:|---:|---:|---:|
'''.replace('\\`', '`')
for name, row in once.items():
    text += (f"| {LABELS[name]} | {v(row, 'prompt_cache_cycles'):,.0f} | {v(row, 'first_cycles'):,.0f} | "
             f"{v(row, 'decode_cycles_per_token'):,.0f} | {v(row, 'total_cycles'):,.0f} | "
             f"{v(row, 'total_ms_50mhz'):.3f} | {v(long[name], 'total_cycles'):,.0f} |\n")

text += '''
Prompt cache cycles run from the clock edge that accepts start to the edge that finishes the prompt's first-pass K/V projection, before the first attention scan. First-character latency runs from the same start edge to the first char_valid. Decode cycles/token are the mean of the 23 intervals between emitted characters. Each ASCII character is one token. The measurements exclude switch entry and the marquee.

## Quartus area and timing

Quartus Prime Lite 20.1.1 fitted the full board design. Area comes from the Fitter. Fmax and the first two slack values use the Slow 1100 mV 85 °C CLOCK_50 model. Worst setup and hold cover all reported CLOCK_50 timing models.

| Variant | ALMs | DSP blocks | M10Ks | Setup ns | Hold ns | Worst setup/hold ns | Fmax MHz | CLOCK_50 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
'''
for name, row in once.items():
    text += (f"| {LABELS[name]} | {v(row, 'alm'):,.0f} | {row['dsp']} | {row['m10k']} | "
             f"{v(row, 'setup_slack_ns'):+.3f} | {v(row, 'hold_slack_ns'):+.3f} | "
             f"{v(row, 'worst_setup_slack_ns'):+.3f} / {v(row, 'worst_hold_slack_ns'):+.3f} | "
             f"{v(row, 'fmax_slow_85c_mhz'):.2f} | {'PASS' if row['clock50_pass']=='True' else 'FAIL'} |\n")

base, pre, wide, div, kv, pipe = (once[name] for name in VARIANTS)
delta = lambda item, field: 100*(1-v(item, field)/v(base, field))
assert len(summary) == 36
assert all(all(row[k] == next(a for a in summary if a['variant'] == row['variant'] and a['prompt'] == row['prompt']
            and a['profile'] == '0')[k] for k in ('first_cycles','decode_cycles','total_cycles')) for row in summary)
text += f'''
## What the comparisons show

- Keeping 16 lanes, GEMV prefetch increased the fraction of GEMV cycles issuing a tile from {v(base,'tile_issue_pct_of_gemv'):.1f}% to {v(pre,'tile_issue_pct_of_gemv'):.1f}% for Once. It reduced time to first character by {delta(pre, 'first_cycles'):.1f}% and mean decode cycles/token by {delta(pre, 'decode_cycles_per_token'):.1f}%.
- Widening to 32 lanes reduced Once latency by {delta(wide,'total_cycles'):.1f}% with {int(wide['dsp'])-int(base['dsp']):+d} DSP blocks relative to baseline. It consumed fewer tile issues to process the same products. Its M10K count was {wide['m10k']} versus {base['m10k']} in the baseline, and its ALM count was {int(wide['alm']):,} versus {int(base['alm']):,}.
- The two-step divider saved {v(base,'divide')-v(div,'divide'):,.0f} cycles across 24 generated characters. The registered MAC added {v(pipe,'total_cycles')-v(base,'total_cycles'):,.0f} cycles to Once. Relative to the baseline, the registered MAC Fmax moved from {v(base,'fmax_slow_85c_mhz'):.2f} to {v(pipe,'fmax_slow_85c_mhz'):.2f} MHz.
- At active context 39, baseline decode took {v(by_context('baseline',39),'cycles'):,.0f} cycles and KV prefetch took {v(by_context('attention_prefetch',39),'cycles'):,.0f}. The first observed decode context where attention was the largest cycle group moved from {crossover('baseline')} to {crossover('attention_prefetch')} tokens with KV prefetch. Baseline attention grows by 132 cycles per additional context token, while KV prefetch grows by 68. These slopes can be checked in the per-context CSV.
- KV prefetch overtakes 32 lanes at active context {min(c for c in range(4,40) if v(by_context('attention_prefetch',c),'cycles') < v(by_context('lanes32',c),'cycles'))} in per-token decode cycles. This comparison holds input length and current decode context constant across the two variants.
- GEMV prefetch brings the crossover forward to context {crossover('gemv_prefetch')} because it reduces GEMV work while attention stays constant in cycles at a matched context. The crossover identifies the largest of GEMV, attention and all remaining work grouped together. Measurements cover decode contexts 4–39 rather than the full 64-position storage capacity.

[Context plot](decode_context.pdf) · [Request-level results](summary.csv) · [Per-token data](tokens.csv) · [Context averages](decode_by_context.csv)

Post-fit resource and timing evidence is available for each build.

{chr(10).join(f"- {LABELS[name]} [Fitter](build/{name}/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/{name}/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/{name}-full.log)" for name in VARIANTS)}

## Relation to 2026 inference hardware

AWS Trainium3SR and Cerebras/NVIDIA illustrate the value of analyzing prompt processing and token generation independently. Google TPU 8i Max illustrates the relationship between context length and the bandwidth needed to feed the computation. On TinyGPT, the analogous experiments measure on-chip weight and KV scheduling on one FPGA, with a fixed model and no claim of throughput comparability to the published systems.

- AWS, December 1, 2026. [Trainium3SR announcement](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip)
- Cerebras, December 1, 2026. [Cerebras and NVIDIA inference announcement](https://investors.cerebras.ai/node/7831/pdf#page=1)
- Google, November 9, 2026. [TPU 8i Max and TPU 8tx announcement](https://blog.google/innovation-and-ai/infrastructure-and-cloud/global-network/tpu-8i-max-and-8tx/)

## Reproduction

Run the scripts from this directory with Python 3.10 or later. The runners use the Windows Intel FPGA Lite 20.1 installation paths. 

1. Run `python build_variants.py` to copy the submission sources into six separate builds and apply the individual changes.
2. Run `python run_study.py profile`, then `python run_study.py full`. The profile measures 3 prompts × 2 model profiles × 24 output tokens per build. The full suite checks 32 continuations × 24 output tokens per build against the same fixed-point reference files.
3. Run `python run_study.py fit` to synthesize, place and route each design for the board.
4. Run `python summarize.py` to validate and export the CSVs. With Matplotlib installed, run `python plot_context.py` to regenerate the figure. Run `python write_report.py` to regenerate this report.

The build folders hold the RTL, simulation work and Quartus reports. Logs are preserved in the logs directory. Milliseconds are converted from ModelSim cycles at 50 MHz. Physical board measurements belong to the original Lab 4 baseline. All experimental builds are evaluated with RTL simulation and post-fit timing.
'''.replace('\\`', '`')

(ROOT / 'REPORT.md').write_text(text.lstrip(), encoding='utf-8')
