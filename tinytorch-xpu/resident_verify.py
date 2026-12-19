"""Check stored A/B results without Quartus or a live board."""
import csv
from pathlib import Path
from statistics import median

def read(name, device):
    path = Path(__file__).parent/'data'/'v02'/(name+'.csv')
    with path.open() as f:
        return [r for r in csv.DictReader(f) if r['device']==device]

def check(condition, message):
    if not condition:
        raise ValueError(message)

def main():
    cpu = read('outputs','cpu')
    board = read('outputs','xpu')
    check([dict(r, device='xpu') for r in cpu]==board, 'simulator mismatch')
    check(sum(len(r['raw'].split()) for r in board)==2513, 'missing values')
    gold = {}
    for r in read('base_outputs','cpu'):
        if r['run']=='0':
            gold.setdefault(r['name'], []).append(r['raw'])
    check(sum(map(len,gold.values()))==57,'baseline missing')
    for r in board:
        if r['case'] in ('first','reset'):
            check(r['raw'].split()==gold[r['name']], 'baseline mismatch')
    losses=[int(r['raw']) for r in board if r['case']=='resident' and r['name']=='loss']
    check(len(losses)==20 and losses[-1]<losses[0], 'SGD progress')
    print('PASS 2513 values, resident losses', losses)
    for device in ('cpu','xpu'):
        baseline=read('base_metrics',device)
        records=read('metrics',device)
        print(device,'cold ms',records[0]['cold_ms'])
        for case in ('reset','resident','inference'):
            group=[r for r in records if r['case']==case]
            check(len(group)==20,'missing trials')
            key='wall_ms' if case=='inference' else 'total_wall_ms'
            old=median(float(r[key]) for r in baseline if r['stage']=='forward')
            new=median(float(r['wall_ms']) for r in group)
            for r in group:
                check(int(r['uploaded'])==(6 if case=='reset' else 0)
                      and int(r['code_words'])==0, 'upload')
                if device=='xpu':
                    check(int(r['cycles'])>0 and int(r['polls'])>=1,'missing counters')
            print(case, 'ms', old, new, 'speedup', round(old/new,2))

if __name__=='__main__':
    main()
