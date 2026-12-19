"""Run on the original XPU-0 image after queue_bench has saved reference outputs."""
from queue_bench import Session,clock,trace,cases,save,check,dest,json
from statistics import median

def main():
    ref=json.loads((dest/'outputs.json').read_text())['cpu']
    records=[]
    outputs=[]
    start=clock()
    with Session('xpu') as s:
        trace(s)
        for i,(case,train,n,batch) in enumerate(cases()):
            begin=clock()
            futures=[s.submit(train,fetch=None if j+1==n*batch else ()) for j in range(n*batch)]
            out=futures[-1].result()
            end=clock()
            wall=(end-(start if case=='cold' else begin))/1000
            outputs.append({k:v.flatten().tolist() for k,v in out.items()})
            check(outputs[-1]==ref[i],f'v0.2 mismatch {i}')
            records.append(dict(trial=i,case=case,mode='train' if train else 'infer',
                repeat=n,batch=batch,wall_us=wall,per_graph_us=wall/(n*batch),
                polls=sum(r['polls'] for r in s.history[-n*batch:]),
                cycles=sum(r['cycles'] for r in s.history[-n*batch:])))
    save('baseline.csv',records)
    (dest/'baseline.json').write_text(json.dumps(outputs))
    print('v0.2 PASS',len(outputs),'cold',records[0]['wall_us'])
    for mode in ('train','infer'):
        for n in (1,100,1000):
            g=[r for r in records if r['mode']==mode and r['case'] in ('single','loop') and r['repeat']==n]
            print(mode,n,median(r['per_graph_us'] for r in g))

if __name__=='__main__':
    main()
