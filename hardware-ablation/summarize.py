import csv
from collections import defaultdict
from pathlib import Path
import re
import sys
from statistics import mean

from build_variants import BUILD, ROOT, VARIANTS

PROFILE_FIELDS = (
    'prompt profile prompt_length total_cycles first_cycles decode_cycles embedding norm quantize '
    'qkv project up down logits gelu score exp value divide emit '
    'qkv_tiles project_tiles up_tiles down_tiles logits_tiles prompt_cache_cycles'
).split()
TOKEN_FIELDS = 'prompt profile token context cycles gemv attention'.split()


def records(name, tag, fields):
    transcript = ROOT / 'logs' / f'{name}-profile.log'
    data = []
    for line in transcript.read_text(errors='replace').splitlines():
        if line.startswith(f'# {tag},'):
            values = next(csv.reader([line.split(',', 1)[1]]))
            row = dict(zip(fields, values, strict=True))
            data.append({key: value if key == 'prompt' else int(value) for key, value in row.items()})
    return data


def fit_metrics(name):
    full_log = (ROOT / 'logs' / f'{name}-full.log').read_text(errors='replace')
    passed = re.findall(r'^# PASS profile=.*24 characters', full_log, re.M)
    if len(passed) != 32 or re.search(r'^# \*\* (?:Error|Fatal):', full_log, re.M):
        raise ValueError(f'{name}: full 32-request comparison did not pass')
    return dict(**read_fit(BUILD / name / 'inference_output'), golden_requests_passed=len(passed))


def read_fit(out):
    fit = (out / 'tinygpt_de1.fit.summary').read_text()
    sta = (out / 'tinygpt_de1.sta.summary').read_text()
    if 'Successful' not in fit:
        raise ValueError(f'{out}: fitting did not succeed')
    timing_report = (out / 'tinygpt_de1.sta.rpt').read_text()
    fmax_match = re.search(r';\s*([\d.]+) MHz\s*;[^;\r\n]+;\s*CLOCK_50\s*;', timing_report)

    def timing(metric):
        match = re.search(rf"(?m)^Type\s*:\s*Slow 1100mV 85C Model {metric} 'CLOCK_50'\s*\nSlack\s*:\s*(-?[\d.]+)", sta)
        return float(match[1])

    def used(label):
        return int(re.search(rf'(?m)^{label}\s*:\s*([\d,]+)', fit)[1].replace(',', ''))

    setup = timing('Setup')
    hold = timing('Hold')
    worst = {}
    for metric in ('Setup', 'Hold'):
        slacks = re.findall(rf"(?m)^Type\s*:[^\r\n]*Model {metric} 'CLOCK_50'\s*\nSlack\s*:\s*(-?[\d.]+)", sta)
        worst[metric] = min(map(float, slacks))
    return dict(alm=used(r'Logic utilization \(in ALMs\)'), dsp=used('Total DSP Blocks'),
                m10k=used('Total RAM Blocks'), setup_slack_ns=setup, hold_slack_ns=hold,
                fmax_slow_85c_mhz=float(fmax_match[1]), worst_setup_slack_ns=worst['Setup'], worst_hold_slack_ns=worst['Hold'],
                clock50_pass=min(worst.values()) >= 0)


def write(name, rows):
    with (ROOT / name).open('w', newline='', encoding='utf-8') as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(simulation_only=False):
    summary, token_rows, context_rows = [], [], []
    for name in VARIANTS:
        profile = records(name, 'PROFILE', PROFILE_FIELDS)
        tokens = records(name, 'TOKEN', TOKEN_FIELDS)
        if len(profile) != 6 or len(tokens) != 144:
            raise ValueError(f'{name}: expected six requests and 144 token measurements')
        fit = {} if simulation_only else fit_metrics(name)
        by_request = defaultdict(list)
        by_context = defaultdict(list)
        for token in tokens:
            key = token['prompt'], token['profile']
            by_request[key].append(token)
            token['other'] = token['cycles'] - token['gemv'] - token['attention']
            token_rows.append(dict(variant=name, **token))
            if token['token'] > 1:
                by_context[token['context']].append(token)
        for row in profile:
            request = by_request[row['prompt'], row['profile']]
            assert [t['token'] for t in request] == list(range(1, 25))
            assert [t['context'] for t in request] == list(range(row['prompt_length'], row['prompt_length'] + 24))
            assert sum(t['cycles'] for t in request) == row['total_cycles']
            assert request[0]['cycles'] == row['first_cycles']
            assert sum(t['cycles'] for t in request[1:]) == row['decode_cycles']
            assert 0 < row['prompt_cache_cycles'] < row['first_cycles']
            gemv = sum(row[key] for key in ('qkv', 'project', 'up', 'down', 'logits'))
            attention = sum(row[key] for key in ('score', 'exp', 'value', 'divide'))
            tile_count = sum(row[key] for key in PROFILE_FIELDS[-6:-1])
            assert sum(t['gemv'] for t in request) == gemv
            assert sum(t['attention'] for t in request) == attention
            summary.append(dict(variant=name, **row, total_ms_50mhz=row['total_cycles']/50_000,
                                first_token_after_cache_cycles=row['first_cycles']-row['prompt_cache_cycles'],
                                prompt_cache_ms_50mhz=row['prompt_cache_cycles']/50_000,
                                first_ms_50mhz=row['first_cycles']/50_000,
                                decode_cycles_per_token=round(row['decode_cycles']/23, 3),
                                decode_ms_per_token_50mhz=round(row['decode_cycles']/23/50_000, 8),
                                gemv_cycles=gemv, attention_cycles=attention,
                                tile_issue_pct_of_gemv=round(100*tile_count/gemv, 3), **fit))
        for context, samples in sorted(by_context.items()):
            averages = {key: mean(t[key] for t in samples) for key in ('cycles', 'gemv', 'attention', 'other')}
            bottleneck = max(('gemv', 'attention', 'other'), key=averages.get)
            context_rows.append(dict(variant=name, context=context, samples=len(samples),
                                     **averages, largest_cycle_group=bottleneck))
    write('summary.csv', summary)
    write('tokens.csv', token_rows)
    write('decode_by_context.csv', context_rows)


if __name__ == '__main__':
    main('--simulation-only' in sys.argv)
