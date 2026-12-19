"""Reproduce A/B measurements without overwriting the original v0.1 archive."""
import csv
import sys
from statistics import median
from time import perf_counter_ns
import bench
from resident_demo import Session, trace

folder = bench.root/'data'/'v02'

def measure(device):
    records, outputs = [], []
    start = perf_counter_ns()
    with Session(device) as s:
        w, x = trace(s)
        initial = w.raw().copy()
        def launch(case, run, training=True, feed=None):
            t = perf_counter_ns()
            values = s.submit(training, feed=feed).result()
            end = perf_counter_ns()
            records.append(dict(case=case, run=run, wall_ms=(end-t)/1e6,
                                cold_ms=(end-start)/1e6 if case=='first' else '',
                                startup_us=s.start_us, compile_us=s.compile_us, **s.history[-1]))
            for name, data in values.items():
                outputs.append(dict(device=device, case=case, run=run, name=name,
                                    raw=' '.join(map(str,data.flat))))
            return values
        launch('first', 0)
        for i in range(20):
            launch('reset', i, feed={w:initial})
        for i in range(20):
            last = launch('resident', i)
        launch('switch', 0, False)
        for i in range(20):
            pred = launch('inference', i, False)
            bench.check((pred['pred']==last['pred']).all(), 'stale inference')
        # Queue dependent steps, skip all intermediate tensor transfers.
        pending = [s.submit(fetch=()) for _ in range(4)]
        final = s.submit(False).result()
        for future in pending:
            bench.check(future.result()=={}, 'unexpected fetch')
        outputs.append(dict(device=device,case='queued',run=0,name='pred',
                            raw=' '.join(map(str, final['pred'].flat))))
    return records, outputs

def main():
    folder.mkdir(exist_ok=True)
    if '--baseline' in sys.argv:
        save = bench.save
        bench.save = lambda name,rows: save('v02/base_'+name,rows)
        sys.argv.append('--board')
        try:
            bench.main()
        finally:
            bench.save = save
    with (folder/'base_outputs.csv').open() as f:
        gold = {}
        for row in csv.DictReader(f):
            if row['device']=='cpu' and row['run']=='0':
                gold.setdefault(row['name'],[]).append(row['raw'])
    bench.check(sum(map(len,gold.values()))==57,'baseline')
    cpu, ref = measure('cpu')
    fpga, got = measure('xpu')
    for rows in (ref,got):
        for row in rows:
            if row['case'] in ('first','reset'):
                bench.check(row['raw'].split()==gold[row['name']],str(row))
    bench.check(len(ref)==len(got),'output count')
    for a,b in zip(ref,got):
        bench.check(dict(a,device='xpu')==b,str((a,b)))
    for a,b in zip(cpu,fpga):
        bench.check(all(a[k]==b[k] for k in ('commands','macs','vector','downloaded')), 'work')
        if b['case'] in ('resident','inference'):
            bench.check(b['uploaded']==b['code_words']==0,'unexpected upload')
    bench.save('v02/metrics.csv',cpu+fpga)
    bench.save('v02/outputs.csv',ref+got)
    print('PASS',sum(len(r['raw'].split()) for r in got),'raw values')
    for records in (cpu,fpga):
        print(records[0]['device'],'cold',records[0]['cold_ms'])
        for case in ('first','reset','resident','switch','inference'):
            group=[r for r in records if r['case']==case]
            print(case,median(r['wall_ms'] for r in group),group[0]['cycles'])

if __name__=='__main__':
    main()
