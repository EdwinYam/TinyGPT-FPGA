from collections import defaultdict
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

from build_variants import ROOT, VARIANTS
from summarize import records, TOKEN_FIELDS

LABELS = ('16-lane baseline', '16-lane GEMV prefetch', '32 lanes', 'Two-step divider',
          'KV prefetch', 'Pipelined MAC')
COLORS = ('#323949', '#2064ac', '#8c4bac', '#c56d0f', '#12816e', '#a83e45')


def series(variant):
    grouped = defaultdict(list)
    for token in records(variant, 'TOKEN', TOKEN_FIELDS):
        if token['token'] > 1:
            grouped[token['context']].append(token)
    return sorted(grouped), grouped


fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), layout='constrained')
for variant, label, color in zip(VARIANTS, LABELS, COLORS, strict=True):
    context, grouped = series(variant)
    axes[0].plot(context, [mean(r['cycles'] for r in grouped[c]) for c in context],
                 label=label, color=color, linewidth=2)
axes[0].set_title('Decode latency by active context', loc='left', fontweight='bold')
axes[0].legend(loc='upper left', frameon=False, fontsize=9)

baseline_x, baseline = series('baseline')
kv_x, kv = series('attention_prefetch')
gemv_x, gemv = series('gemv_prefetch')
axes[1].plot(baseline_x, [mean(r['attention'] for r in baseline[c]) for c in baseline_x],
             color=COLORS[0], linestyle='-', linewidth=2, label='Attention baseline')
axes[1].plot(kv_x, [mean(r['attention'] for r in kv[c]) for c in kv_x],
             color=COLORS[4], linewidth=2, label='Attention with KV prefetch')
axes[1].plot(baseline_x, [mean(r['gemv'] for r in baseline[c]) for c in baseline_x],
             color=COLORS[0], linestyle='--', linewidth=2, label='GEMV baseline')
axes[1].plot(gemv_x, [mean(r['gemv'] for r in gemv[c]) for c in gemv_x],
             color=COLORS[1], linestyle='--', linewidth=2, label='GEMV with weight prefetch')
axes[1].set_title('Where decode spends its cycles', loc='left', fontweight='bold')
axes[1].legend(loc='upper left', frameon=False, fontsize=9)
for axis in axes:
    axis.set_xlabel('Active context (tokens)')
    axis.set_ylabel('Cycles per generated token')
    axis.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    axis.grid(axis='y', color='#d7dce4')
    axis.spines[['top', 'right']].set_visible(False)
fig.savefig(ROOT / 'decode_context.png', dpi=190, facecolor='white')
fig.savefig(ROOT / 'decode_context.pdf', facecolor='white')
