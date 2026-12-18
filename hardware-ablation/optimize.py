"""Closed-loop, bounded TinyGPT v1 search. Only verified improvements advance."""
import argparse
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import subprocess
from statistics import mean

from evaluate import HERE, ROLES, digest, read_sim, require, write_json
from factory import ROOT, RUNS, PHASES, archive, call, load, rank, rows, trace
from generate_rtl import generate
from ladder import consolidate
from resume_board import compare
from schedule_model import cost


@dataclass(frozen=True)
class Design:
    steps: int = 24
    v: int = 1
    qk: int = 2

    def phases(self,c):
        groups = (c+self.v-1)//self.v
        weighted = 32*(groups+1)
        return dict(weighted_v=weighted, divider_control=cost(groups,self.steps)-weighted,
                    qk=2+32*c//self.qk)

    def options(self):
        if self.steps == 24:
            yield "div12", replace(self,steps=12)
        if self.v == 1:
            for n in (2,4):
                yield f"v{n}", replace(self,v=n)
        if self.qk == 2:
            yield "qk4", replace(self,qk=4)


def validate(data, design):
    for key,r in data.items():
        for k,x in design.phases(int(r["context"])).items():
            require(int(r[k]) == x, f"Schedule mismatch at {key} {k}")


def scan(data,design):
    validate(data,design)
    result = {}
    for action,variant in design.options():
        delta = []
        for r in data.values():
            alt = variant.phases(int(r["context"]))
            delta.append(sum(int(r[k])-x for k,x in alt.items()))
        result[action] = sum(delta)/32
    return dict(sorted(result.items(),key=lambda item:-item[1]))


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()


def record_source(name):
    path = "build/"+name
    git("add","-f","--",path)
    git("commit","--only","-m","Generate isolated v1 candidate "+name,"--",path)
    return git("rev-parse","HEAD")


def verify(out, before, after, design, variant, board):
    status = load(out/"status.json")
    manifest = load(out/"manifest.json")
    require(status["modelsim"] == status["timing"] == status["result"] == "pass","Incomplete eval")
    require(bool(manifest["requested_board"]) == board, "Evidence mode differs")
    result = dict(status=status,fit=load(out/"quartus.json"))
    if board:
        require(status["board"] == "pass" and status.get("restore") == "Lab 4 reference verified, Once = 191667 cycles",
                "Board or restore not verified")
    runs, traces = {}, []
    for role,folder,shape in zip(ROLES,(before,after),(design,variant)):
        pm = load(folder/"manifest.json")
        p = manifest["projects"][role]
        require(pm["project"] == p["name"] and pm["input_hashes"] == p["sha256"], "Source/profile mismatch")
        data = trace(folder)
        validate(data,shape)
        traces.append(data)
        log = out/"logs"/role
        requests,tokens = runs[role] = read_sim(log/"full.log")
        for i,t in tokens.items():
            require(int(data[i]["cycles"]) == t["cycles"] and int(data[i]["context"]) == t["context"], "Trace changed interval")
        totals = []
        for j in range(1,6):
            repeated,_ = read_sim(log/f"repeat-{j}.log", True)
            for i,r in repeated.items():
                require(r == requests[i], "Repeat changed")
                totals.append(r["total_cycles"])
        result[role] = dict(profile=folder.name, ranking=rank(data), mean_total=mean(r["total_cycles"] for r in requests.values()),
                            once_median=sorted(totals)[2], once_range=[min(totals),max(totals)],shape=asdict(shape))
    for i,row in traces[0].items():
        for k in PHASES:
            if k not in design.phases(int(row["context"])):
                require(row[k] == traces[1][i][k], f"Unexplained phase change {k} at {i}")
    if board:
        compare(out,runs)
    pairs = rows(out/"comparison.csv")
    require(len(pairs)==32 and len(rows(out/"tokens.csv"))==1536 and len(rows(out/"repeats.csv"))==10, "Bad coverage")
    result["attributed_intervals"] = len(traces[0])
    result["mean_paired_total_reduction_pct"] = mean(float(r["total_reduction_pct"]) for r in pairs)
    saved = result["baseline"]["mean_total"]-result["candidate"]["mean_total"]
    result["mean_saved"] = saved
    require(saved == sum(sum(int(r[k])-x for k,x in variant.phases(int(r["context"])).items()) for r in traces[0].values())/32,
            "Measured total differs from schedule")
    result["next_scores"] = scan(traces[1],variant)
    result["decision"] = "accept" if saved>0 and all(float(r["total_cycles_delta"]) <= 0 and float(r["first_cycles_delta"])<=0 for r in pairs) else "reject"
    write_json(out/"audit.json",result)
    return result


def evaluate_round(base,name,out,before,after,design,variant,action,scores,board):
    plan = dict(base=base, name=name, action=action, baseline=asdict(design), candidate=asdict(variant),
                predicted_cycles_saved=scores, generator_sha256=digest(ROOT/"generate_rtl.py"))
    require(not (HERE/".jtag.lock").exists(), "Outstanding JTAG lock")
    require(not git("status","--porcelain","--untracked-files=no"), "Uncommitted changes before candidate generation")
    before_plan = out.with_name(out.name+"-plan")
    before_plan.mkdir()
    plan["parent_commit"] = git("rev-parse","HEAD")
    write_json(before_plan/"plan.json",plan)
    try:
        generate(base,name,action)
        plan["commit"] = record_source(name)
        print("Committed",plan["commit"],flush=True)
        write_json(before_plan/"plan.json",plan)
        if action=="div12":
            from check_divider import check
            boundary = before_plan/"boundary"
            check(boundary,base,name)
            write_json(before_plan/"boundary.json", load(boundary/"result.json"))
        hypothesis = f"{action}: save {scores[action]} mean cycles per request by changing {design} to {variant}, preserving all v1 bytes at 50 MHz."
        try:
            call("evaluate.py",name,"--baseline",base,"--out",out,"--hypothesis",hypothesis,"--board" if board else "--fit")
        except subprocess.CalledProcessError:
            status = load(out/"status.json")
            if status["timing"]=="fail" or (status["modelsim"]=="error" and status["board"]=="not run"):
                write_json(out/"rejection.json",dict(reason=status, action=action))
                return False
            raise
        call("profile_token_phases.py",name,"--out",after)
        result = verify(out,before,after,design,variant,board)
        print(name,result["decision"],result["mean_saved"],result["next_scores"],flush=True)
        return result["decision"]=="accept"
    except BaseException as exc:
        write_json(before_plan/"failure.json",dict(error=str(exc), action=action))
        raise
    finally:
        archive(out,before_plan,before_plan/"boundary",before,after)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--board",action="store_true",help="Explicit temporary programming authorization required")
    parser.add_argument("--rounds",type=int,help="Optional cap, otherwise exhaust the supported transforms")
    parser.add_argument("--from-div12",action="store_true",help="Verify and continue the 2026-12-15 divider board run")
    parser.add_argument("--extend",nargs=2,action="append",metavar=("EVAL","PROFILE"),
                        help="Append a verified v1 successor and matching trace to the divider seed")
    args = parser.parse_args()
    require(not args.extend or args.from_div12, "Use --from-div12 with --extend")
    require(not args.from_div12 or args.board, "Use board mode to continue verified hardware ladder")
    require(args.rounds is None or args.rounds>0, "Expected positive round cap")
    require(not (HERE/".jtag.lock").exists(), "Check outstanding JTAG restoration")
    require(not git("status","--porcelain","--untracked-files=no"),"Commit tracked changes first")
    call("evaluate.py","--doctor")
    if args.board:
        from eval_board import detected
        detected()
    stamp = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S%f")
    session = RUNS/("search-"+stamp)
    session.mkdir()
    print("Search",session,flush=True)
    base,design = "gelu_stream",Design()
    before = session/"initial"
    history, accepted = [], []
    if args.from_div12:
        first = RUNS/"f03-div12-board"
        before = RUNS/"profile-div12-1215"
        variant = Design(steps=12)
        result = verify(first,RUNS/"profile-stream-1215",before,design,variant,True)
        require(result["decision"]=="accept","Divider gate failed")
        archive(first,before)
        print("Verified initial divider",result["mean_saved"],flush=True)
        accepted.append((first,None))
        base,design = "stream_div12",variant
    else:
        call("profile_token_phases.py",base,"--out",before)
        archive(before)
    for run_id,trace_id in args.extend or []:
        out,after = [(RUNS/n).resolve() for n in (run_id,trace_id)]
        require(out.parent==after.parent==RUNS.resolve(),"Choose direct run names")
        manifest = load(out/"manifest.json")
        projects = manifest["projects"]
        require(projects["baseline"]["name"]==base,"Extension comparator changed")
        next_trace = trace(after)
        matches = [d for _,d in design.options() if all(
            all(int(r[k])==x for k,x in d.phases(int(r["context"])).items()) for r in next_trace.values())]
        require(len(matches)==1,"Unrecognized successor schedule")
        variant = matches[0]
        result = verify(out,before,after,design,variant,True)
        require(result["decision"]=="accept","Extension gate failed")
        archive(out,after)
        accepted.append((out,None))
        base,design,before=projects["candidate"]["name"],variant,after
        print("Verified extension",base,variant,flush=True)
    rejected = set()
    while True:
        scores = scan(trace(before),design)
        options = [a for a,x in scores.items() if x>0 and a not in rejected]
        action = ("div12" if not history and "div12" in options else next(iter(options),None))
        state = dict(best=base, design=asdict(design), history=history, scores=scores, next_action=action, board=args.board)
        write_json(session/"search.json",state)
        if not action or (args.rounds and len(history)>=args.rounds):
            break
        variant = dict(design.options())[action]
        name = f"s{stamp}_{len(history)}_{action}"
        out = RUNS/name
        after = RUNS/(name+"-trace")
        print("Selected",action,scores,flush=True)
        try:
            ok = evaluate_round(base,name,out,before,after,design,variant,action,scores,args.board)
        except BaseException as exc:
            state.update(interrupted=name,error=str(exc))
            write_json(session/"search.json",state)
            archive(session)
            raise
        history.append(dict(run=name,action=action,accepted=ok))
        if ok:
            accepted.append((out,None))
            base,design,before = name,variant,after
            rejected.clear()
        else:
            rejected.add(action)
        write_json(session/"progress.json",dict(best=base,history=history,design=asdict(design)))
        archive(session)
    if args.board and accepted:
        consolidate(accepted,session)
    archive(session)
    print("Best",base,"remaining",scores,flush=True)


if __name__=="__main__":
    main()
