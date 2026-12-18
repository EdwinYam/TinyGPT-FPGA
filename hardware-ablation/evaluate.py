import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from statistics import mean, median
import subprocess
import sys

from build_variants import BUILD, ROOT
from run_study import QUARTUS, VSIM


HERE = ROOT/'evaluation'
REFERENCE = 'combined32'
REVISION = 'tinygpt_de1'
CLOCK_HZ = 50_000_000
OUTPUT_TOKENS = 24
REPEATS = 5
ROLES = ('baseline', 'candidate')
VECTORS = HERE/'vectors-v1.txt'
FIXTURE_HASH = 'f46c29d7f2b71bed0f10294f601337cbbb81d247c32e98cb7eede04464217f5e'
SDC_HASH = 'e6a947f30a5b9f8ba51510617eb512fd0f0d7eec5623885521209ef71ee6a455'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def project(name):
    source = (BUILD/name).resolve()
    require(source.parent == BUILD.resolve() and source.is_dir(), f'Unknown build {name!r}; use a direct child of build/')
    return source


def command(args, cwd, log):
    with log.open('w', encoding='utf-8') as sink:
        proc = subprocess.run(args, cwd=cwd, stdout=sink, stderr=subprocess.STDOUT)
    if proc.returncode:
        raise RuntimeError(f'{Path(args[0]).name} failed ({proc.returncode}); see {log}')


def write_json(path, value):
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2)+chr(10), encoding='utf-8')
    temporary.replace(path)


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fixture(path=VECTORS):
    require(digest(path) == FIXTURE_HASH, 'The v1 fixture hash changed')
    rows = [(bytes.fromhex(prompt).decode('ascii'), int(profile), expected.lower())
            for prompt, expected, profile in (line.split() for line in path.read_text().splitlines())]
    require(len(rows)==32 and len({(p,m) for p,m,_ in rows})==32 and
            all(1<=len(p)<=16 and m in (0,1) and len(bytes.fromhex(o))==OUTPUT_TOKENS for p,m,o in rows),
            'Invalid evaluation fixture')
    return rows


def reference():
    source=project(REFERENCE)
    expected=json.loads((HERE/'reference-v1.json').read_text())
    require(all((source/name).is_file() and digest(source/name)==sha for name,sha in expected.items()),
            'The frozen combined32 reference differs from reference-v1.json')
    return source


def qsf_contract(path):
    return [line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith('#')
            and not re.match(r'^\s*set_global_assignment -name SYSTEMVERILOG_FILE\s', line)]


def snapshot(source, out):
    require(digest(source/'inference_rom/board_vectors.txt') == FIXTURE_HASH,
            f'{source.name}: golden vectors differ from v1')
    require(digest(source/f'{REVISION}.sdc') == SDC_HASH, f'{source.name}: 50 MHz SDC differs from v1')
    require(qsf_contract(source/f'{REVISION}.qsf') == qsf_contract(reference()/f'{REVISION}.qsf'),
            f'{source.name}: Quartus device, pins, or build options differ from the v1 reference')
    out.mkdir()
    for folder in ('rtl','inference_rom'):
        shutil.copytree(source/folder,out/folder)
    for ext in ('qpf','qsf','sdc'):
        name=f'{REVISION}.{ext}'
        shutil.copy2(source/name,out/name)
    shutil.copy2(VECTORS,out/'eval-vectors.txt')
    shutil.copy2(HERE/'tinygpt_eval_tb.sv',out/'tinygpt_eval_tb.sv')
    return {p.relative_to(out).as_posix(): digest(p) for p in sorted(out.rglob('*')) if p.is_file()}


def prepare_sim(out, logs):
    qsf = (out/f'{REVISION}.qsf').read_text()
    rtl = re.findall(r'(?m)^\s*set_global_assignment -name SYSTEMVERILOG_FILE\s+("[^"]+"|[^\s#]+)',qsf)
    require(bool(rtl), f'{out}: no Quartus SystemVerilog inputs')
    paths = [Path(p.strip('"')) for p in rtl]
    for path in paths:
        require(not path.is_absolute() and '..' not in path.parts and (out/path).is_file(),
                f'Invalid project-local SystemVerilog path {path}')
    path_args = ' '.join('{' + p.as_posix() + '}' for p in paths)
    (out/'compile.do').write_text(f'''onerror {{quit -force -code 1}}
vlib work
vlog -sv {path_args} tinygpt_eval_tb.sv
quit -force -code 0
''',encoding='ascii')
    command([VSIM,'-c','-l','compile.transcript','-do','compile.do'],out,logs/'compile.log')


def simulate(out, logs, label, once=False):
    script = out/('once.do' if once else 'full.do')
    plusarg = ' +once' if once else ''
    script.write_text(f'''onerror {{quit -force -code 1}}
vsim -onfinish stop -voptargs=+acc work.tinygpt_eval_tb{plusarg}
run -all
if {{[examine -radix unsigned /tinygpt_eval_tb/test_passed] ne "1"}} {{quit -force -code 1}}
quit -force -code 0
''',encoding='ascii')
    log = logs/f'{label}.log'
    command([VSIM,'-c','-l',f'{label}.transcript','-do',script.name],out,log)
    return read_sim(log,once)


def read_sim(log, once=False):
    cases = fixture()
    expected_ids = {i for i,(prompt,profile,_) in enumerate(cases)
                    if not once or (prompt,profile)==('Once',0)}
    requests, tokens = {}, {}
    text=log.read_text(errors='replace')
    require(not re.search(r'^# \*\* (?:Fatal|Error):',text,re.M),f'{log}: simulator failure')
    for line in text.splitlines():
        if line.startswith('# EVAL_TOKEN,'):
            i, token, context, cycles = map(int,line.split(',')[1:])
            require((i,token) not in tokens and cycles>0, f'{log}: invalid token sample')
            tokens[i,token] = dict(request_id=i,token=token,context=context,cycles=cycles)
        if line.startswith('# EVAL_REQUEST,'):
            _, raw_id, profile, hex_prompt, first, last, total = line.split(',')
            i,profile,first,last,total = map(int,(raw_id,profile,first,last,total))
            prompt = bytes.fromhex(hex_prompt).decode('ascii')
            require(i in expected_ids and i not in requests and (prompt,profile)==cases[i][:2],
                    f'{log}: unexpected request {i}')
            require(0<first<=last<=total, f'{log}: invalid request timing {i}')
            requests[i] = dict(request_id=i,prompt=prompt,profile=profile,prompt_length=len(prompt),
                               first_cycles=first,first_us=first/(CLOCK_HZ/1_000_000),
                               decode_cycles_per_token=(last-first)/(OUTPUT_TOKENS-1),
                               total_cycles=total,total_ms=total/(CLOCK_HZ/1_000))
    require(requests.keys()==expected_ids and len(tokens)==len(requests)*OUTPUT_TOKENS,
            f'{log}: wrong coverage')
    for i, row in requests.items():
        samples=[tokens[i,t] for t in range(1,OUTPUT_TOKENS+1)]
        require(samples[0]['cycles']==row['first_cycles'] and
                sum(t['cycles'] for t in samples)==round(row['first_cycles']+row['decode_cycles_per_token']*(OUTPUT_TOKENS-1))
                and all(t['context']==row['prompt_length']+t['token']-1 for t in samples),
                f'{log}: token accounting mismatch {i}')
    return requests,tokens


def reuse_baseline_fit(previous, out, manifest):
    """Reuse only a verified baseline build with identical snapshotted inputs."""
    from summarize import read_fit

    old=json.loads((previous/'manifest.json').read_text())
    status=json.loads((previous/'status.json').read_text())
    claimed=json.loads((previous/'quartus.json').read_text())['baseline']
    require(status['result']=='pass' and status['timing']=='pass' and claimed['clock50_pass'],
            'Baseline reuse requires a completed run with passing timing')
    require(old['schema']==manifest['schema'] and old['quartus']==manifest['quartus'] and
            old['projects']['baseline']['sha256']==manifest['projects']['baseline']['sha256'],
            'Baseline reuse requires identical input hashes, protocol and Quartus path')
    fitted=previous/'baseline'/'inference_output'
    summary=(fitted/f'{REVISION}.fit.summary').read_text()
    version=re.search(r'^Quartus Prime Version\s*:\s*(.+)$',summary,re.M)
    installed=subprocess.run([QUARTUS,'--version'],capture_output=True,text=True,check=True).stdout
    require(version is not None and version[1].split(' SJ ')[0] in installed,
            'Baseline reuse requires the same Quartus version and build')
    fingerprint=digest(fitted/f'{REVISION}.sof')
    require(fingerprint==claimed['bitstream_sha256'],'Baseline bitstream hash differs from its report')
    metrics=read_fit(fitted)
    require(all(claimed[k]==value for k,value in metrics.items()),'Baseline TimeQuest evidence differs')
    shutil.copytree(fitted,out/'baseline'/'inference_output')
    shutil.copy2(previous/'logs'/'baseline'/'quartus.log',out/'logs'/'baseline'/'quartus.log')
    return dict(**metrics, bitstream_sha256=fingerprint, reused_from=str(previous))


def evaluate(args, out, status):
    cases = fixture()
    sources = dict(zip(ROLES,map(project,(args.baseline,args.candidate)),strict=True))
    logs=out/'logs'
    logs.mkdir()
    manifest = dict(schema='tinygpt-eval-v1', utc_started=datetime.now(timezone.utc).isoformat(),
                    hypothesis=args.hypothesis, clock_hz=CLOCK_HZ, fixture_sha256=FIXTURE_HASH,
                    output_tokens=OUTPUT_TOKENS, repeats=REPEATS, requested_fit=args.fit or args.board,
                    requested_board=args.board, modelsim=str(VSIM),quartus=str(QUARTUS),projects={})
    for role,source in sources.items():
        manifest['projects'][role] = dict(name=source.name, source=str(source), sha256=snapshot(source,out/role))
    write_json(out/'manifest.json',manifest)
    status['modelsim']='running'
    write_json(out/'status.json',status)
    with ThreadPoolExecutor(max_workers=2) as pool:
        def full(role):
            role_logs=logs/role
            role_logs.mkdir()
            prepare_sim(out/role,role_logs)
            return simulate(out/role,role_logs,'full')
        runs=dict(zip(ROLES,pool.map(full,ROLES),strict=True))

    all_requests, all_tokens, deltas = [],[],[]
    for role in ROLES:
        requests,tokens=runs[role]
        all_requests.extend(dict(role=role,**row) for _,row in sorted(requests.items()))
        all_tokens.extend(dict(role=role,prompt=cases[i][0],profile=cases[i][1],**row)
                          for (i,_),row in sorted(tokens.items()))
    for i in range(len(cases)):
        before,after=(runs[role][0][i] for role in ROLES)
        deltas.append(dict(request_id=i,prompt=before['prompt'],profile=before['profile'],
                           prompt_length=before['prompt_length'],
                           first_cycles_delta=after['first_cycles']-before['first_cycles'],
                           decode_cycles_per_token_delta=after['decode_cycles_per_token']-before['decode_cycles_per_token'],
                           total_cycles_delta=after['total_cycles']-before['total_cycles'],
                           total_reduction_pct=100*(1-after['total_cycles']/before['total_cycles'])))
    write_csv(out/'requests.csv',all_requests)
    write_csv(out/'tokens.csv',all_tokens)
    context_rows=[]
    for context in sorted({t['context'] for t in all_tokens if t['token'] > 1}):
        by_role = [[t['cycles'] for t in all_tokens if t['role']==role
                    and t['token']>1 and t['context']==context] for role in ROLES]
        base, candidate = by_role
        require(bool(base) and len(base)==len(candidate), f'Unpaired context {context}')
        context_rows.append(dict(context=context, samples_per_variant=len(base),
                                 baseline_mean_cycles=mean(base),candidate_mean_cycles=mean(candidate),
                                 reduction_pct=100*(1-mean(candidate)/mean(base))))
    write_csv(out/'context.csv',context_rows)
    write_csv(out/'comparison.csv',deltas)

    repeats = []
    for i in range(1,REPEATS+1):
        for role in ROLES:
            requests,_=simulate(out/role,logs/role,f'repeat-{i}',once=True)
            row=next(iter(requests.values()))
            require(row==runs[role][0][row['request_id']],f'{role}: repeated cycles differ from the full run')
            repeats.append(dict(repeat=i,role=role,**row))
    write_csv(out/'repeats.csv',repeats)

    status['modelsim']='pass'
    write_json(out/'status.json',status)
    fits={}
    try:
        if args.fit or args.board:
            from summarize import read_fit
            status['timing']='running'
            write_json(out/'status.json',status)

            def compile_project(role):
                command([QUARTUS,'--flow','compile',REVISION],out/role,logs/role/'quartus.log')
                output=out/role/'inference_output'
                return dict(**read_fit(output), bitstream_sha256=digest(output/f'{REVISION}.sof'))

            if args.reuse_baseline_fit:
                fits['baseline']=reuse_baseline_fit(args.reuse_baseline_fit.resolve(),out,manifest)
                fits['candidate']=compile_project('candidate')
            else:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    fits=dict(zip(ROLES,pool.map(compile_project,ROLES),strict=True))
            status['timing']='pass' if all(f['clock50_pass'] for f in fits.values()) else 'fail'
            write_json(out/'quartus.json',fits)
            write_json(out/'status.json',status)

        if args.board:
            if status['timing']=='pass':
                from eval_board import run_board
                status['board']='running'
                run_board(out,runs,status)
            else:
                status['board']='skipped: CLOCK_50 timing failed'
    except Exception:
        for stage in ('timing','board'):
            if status[stage]=='running':
                status[stage]='error'
        raise
    finally:
        report(out,manifest,runs,repeats,deltas,fits,status)
    return status['timing']!='fail' and (not args.board or status['board']=='pass')


def report(out, manifest,runs,repeats,deltas,fits,status):
    lines=['# TinyGPT evaluation','',manifest['hypothesis'],'',
           'First character: accepted start to first char_valid. Decode: mean of the remaining 23 intervals. '
           'Total: accepted start to done. Times use 50 MHz. The evaluation excludes prompt entry and the display.',
           '', '| Variant | Once first cycles | Once decode cycles/token | Once total cycles | Once total ms |',
           '|---|---:|---:|---:|---:|']
    for role in ROLES:
        row=next(r for r in runs[role][0].values() if r['prompt']=='Once' and r['profile']==0)
        name=manifest['projects'][role]['name']
        lines.append(f"| {role} ({name}) | {row['first_cycles']:,} | {row['decode_cycles_per_token']:,.2f} | "
                     f"{row['total_cycles']:,} | {row['total_ms']:.3f} |")
    savings=[row['total_reduction_pct'] for row in deltas]
    lines.extend(['',f'Across the 32 paired requests, total cycle reduction was {min(savings):.2f}% to '
                  f'{max(savings):.2f}% (mean {mean(savings):.2f}%).',
                  '', 'Five alternating ModelSim repeats of Once, profile 0.', ''])
    for role in ROLES:
        samples=[r['total_cycles'] for r in repeats if r['role']==role]
        lines.append(f'- {role}: {median(samples):,} median cycles, {min(samples):,}–{max(samples):,} range.')
    if fits:
        lines.extend(['','| Variant | ALM | DSP | M10K | Worst setup / hold ns | 50 MHz |',
                      '|---|---:|---:|---:|---:|---|'])
        for role,f in fits.items():
            lines.append(f"| {role} | {f['alm']} | {f['dsp']} | {f['m10k']} | "
                         f"{f['worst_setup_slack_ns']:+.3f} / {f['worst_hold_slack_ns']:+.3f} | "
                         f"{'PASS' if f['clock50_pass'] else 'FAIL'} |")
    for role, fit in fits.items():
        if 'reused_from' in fit:
            lines.extend(['',f"{role}: verified Quartus evidence reused from {fit['reused_from']}."])
    lines.extend(['',f"ModelSim: {status['modelsim']}. Quartus timing: {status['timing']}. Board: {status['board']}.",
                  '', '[Per-request metrics](requests.csv) · [Paired deltas](comparison.csv) · '
                  '[Per-token measurements](tokens.csv) · [Decode by context](context.csv) · [Repeats](repeats.csv) · [Run manifest](manifest.json)'])
    if 'restore' in status:
        lines.extend(['', f"Board checks: {status.get('board_baseline', 'baseline unverified')}; "
                      f"{status.get('board_candidate', 'candidate unverified')}.",
                      f"Lab 4 restore: {status['restore']}.",
                      '[Raw JTAG evidence](logs/board/)'])
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description='Run the versioned TinyGPT FPGA evaluation')
    parser.add_argument('candidate',nargs='?',help='Candidate folder name under build/')
    parser.add_argument('--baseline',default=REFERENCE)
    parser.add_argument('--hypothesis',help='What is changing and what should improve?')
    parser.add_argument('--fit',action='store_true',help='Run Quartus on both snapshots')
    parser.add_argument('--board',action='store_true',help='Fit and temporarily program the connected DE1-SoC')
    parser.add_argument('--doctor',action='store_true',help='Read-only check of tools, fixture and reference')
    parser.add_argument('--out',type=Path,help='New directory to contain all evidence')
    parser.add_argument('--reuse-baseline-fit',type=Path,help='Reuse a matching baseline fit from a verified v1 run')
    args=parser.parse_args()
    fixture()
    reference()
    require(VSIM.is_file(),'ModelSim executable not found')
    if args.doctor:
        require(QUARTUS.is_file(),'Quartus executable not found')
        print(f'TinyGPT eval v1 ready: 32 vectors, 50 MHz, reference={REFERENCE}')
        return 0
    if not args.candidate or not args.hypothesis:
        parser.error('candidate and --hypothesis are required unless using --doctor')
    if args.reuse_baseline_fit and not (args.fit or args.board):
        parser.error('--reuse-baseline-fit requires --fit or --board')
    if args.fit or args.board:
        require(QUARTUS.is_file(),'Quartus executable not found')
    if args.board:
        from eval_board import detected
        detected()
    project(args.candidate)
    project(args.baseline)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=(args.out or HERE/'runs'/f'{stamp}-{args.candidate}').resolve()
    out.mkdir(parents=True,exist_ok=False)
    print(f'Evidence: {out}',flush=True)
    status=dict(modelsim='pending',timing='not run',board='not run',result='running')
    write_json(out/'status.json',status)
    try:
        passed=evaluate(args,out,status)
        status['result']='pass' if passed else 'fail'
        print(f"Evaluation {status['result']}: {out/'REPORT.md'}",flush=True)
        return 0 if passed else 1
    except Exception as exc:
        if status['modelsim']=='running':
            status['modelsim']='error'
        status.update(result='fail',error=str(exc))
        raise
    finally:
        write_json(out/'status.json',status)


if __name__=='__main__':
    sys.exit(main())
