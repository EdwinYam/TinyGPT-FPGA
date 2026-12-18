"""Profile, evaluate and audit a lossless TinyGPT v1 experiment."""
import argparse
import csv
from datetime import datetime, timezone
import json
from statistics import mean, median
import subprocess
import sys

import build_gelu_peak as peak
import build_gelu_stream as stream
from evaluate import HERE, ROLES, read_sim, require, write_json
from profile_token_phases import PHASES

ROOT = HERE.parent
RUNS = HERE / "runs"
RECIPES = {
    "norm": (peak.BASE.removesuffix("_norm_peak"), peak.BASE, "Skip 31 scan cycles per normalized vector at 50 MHz.", "activation_quant"),
    "peak": (peak.BASE, peak.NAME, peak.CLAIM, "activation_quant"),
    "stream": (stream.BASE, stream.NAME, stream.CLAIM, "gelu"),
}


def rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load(path):
    return json.loads(path.read_text())


def trace(folder):
    data = rows(folder / "phases.csv")
    indexed = {(int(r["request_id"]), int(r["token"])): r for r in data}
    require(len(data) == len(indexed) == 768, "Incomplete profile")
    for r in data:
        require(sum(int(r[k]) for k in PHASES) == int(r["cycles"]), "Bad phase sum")
    return indexed


def rank(data):
    result = {}
    for bucket, test in [("first", lambda t,c: t == 1),
                         ("decode", lambda t,c: t > 1),
                         ("short", lambda t,c: t > 1 and c <= 16),
                         ("long", lambda t,c: t > 1 and c > 16)]:
        group = [r for (_, t), r in data.items() if test(t, int(r["context"]))]
        costs = {k: mean(int(r[k]) for r in group) for k in PHASES}
        result[bucket] = dict(n=len(group), cycles=mean(int(r["cycles"]) for r in group),
                              phases=dict(sorted(costs.items(), key=lambda kv: -kv[1])))
    return result


def audit(key, out, before, after):
    base, candidate, _, phase = RECIPES[key]
    status = load(out / "status.json")
    manifest = load(out / "manifest.json")
    require(status["modelsim"] == "pass", "Simulation did not finish")
    result = {"recipe": key, "status": status, "phase": phase}
    traces = []
    for role, folder, name in zip(ROLES, (before, after), (base, candidate)):
        project = manifest["projects"][role]
        pm = load(folder / "manifest.json")
        require(pm["project"] == project["name"] == name and pm["input_hashes"] == project["sha256"],
                "Profile and evaluated snapshot differ")
        data = trace(folder)
        traces.append(data)
        logs = out / "logs" / role
        requests, tokens = read_sim(logs / "full.log")
        for i, token in tokens.items():
            require(int(data[i]["cycles"]) == token["cycles"] and int(data[i]["context"]) == token["context"],
                    "Instrumented trace changed timing")
        totals = []
        for j in range(1, 6):
            repeated, _ = read_sim(logs / f"repeat-{j}.log", True)
            for i, row in repeated.items():
                require(row == requests[i], "Repeat drift")
                totals.append(row["total_cycles"])
        result[role] = dict(profile=folder.name, ranking=rank(data), once_median=median(totals),
                            once_range=[min(totals), max(totals)], mean_total=mean(r["total_cycles"] for r in requests.values()))
    require(len(rows(out/"tokens.csv")) == 1536 and len(rows(out/"comparison.csv")) == 32
            and len(rows(out/"repeats.csv")) == 10, "Coverage differs")
    for i, r in traces[0].items():
        s = traces[1][i]
        expected = (31 * (int(r["context"]) + 2 if i[1] == 1 else 3)) if key == "norm" else 127
        for k in PHASES:
            require(int(r[k]) - int(s[k]) == (expected if k == phase else 0), f"Unexpected delta {i} {k}")
    result["attributed_intervals"] = len(traces[0])
    result["mean_paired_total_reduction_pct"] = mean(float(r["total_reduction_pct"]) for r in rows(out/"comparison.csv"))
    if (out/"quartus.json").exists():
        result["fit"] = load(out/"quartus.json")
    result["decision"] = "pending" if status["result"] == "running" else "reject"
    if status["result"] == "pass" and status["timing"] == "pass":
        if status["board"] == "not run":
            result["decision"] = "board pending"
        elif status["board"] == "pass" and "191667" in status.get("restore", ""):
            result["decision"] = "board verified"
    write_json(out/"audit.json", result)
    return result


def call(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def archive(out, *profiles):
    files = []
    for folder in (out, *profiles):
        if not folder.is_dir():
            continue
        files.extend(p for p in folder.iterdir() if p.is_file() and p.suffix in {".md",".json",".csv",".tcl"})
        files.extend((folder/"logs").rglob("*.log"))
        if folder.name=="boundary":
            files.extend(folder/p for p in ("ref.sv","new.sv","tb.sv","test.do","cases.txt") if (folder/p).is_file())
        for role in ROLES:
            fit = folder/role/"inference_output"
            files.extend(p for p in fit.glob("*") if p.name.endswith((".fit.summary",".sta.summary",".sta.rpt",".sof",".fit.rpt")))
    paths = [str(p.relative_to(ROOT)) for p in files]
    if not paths:
        return
    subprocess.run(["git","add","-f","--",*paths], cwd=ROOT, check=True)
    if subprocess.run(["git","diff","--cached","--quiet","--",*paths], cwd=ROOT).returncode == 0:
        return
    subprocess.run(["git","commit","-m",f"Record v1 evidence {out.name}","--only","--",*paths], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("recipe", choices=[*RECIPES, "chain"])
    parser.add_argument("--board", action="store_true", help="Only with explicit temporary programming authorization")
    parser.add_argument("--archive", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    if args.recipe == "chain":
        runs = [experiment(key, args) for key in RECIPES]
        if args.board:
            from ladder import consolidate
            consolidate([(out,None) for out in runs], runs[-1])
            if args.archive:
                archive(runs[-1])
    else:
        experiment(args.recipe, args)


def experiment(key, args):
    from schedule_model import analyze
    from resume_board import compare
    base, candidate, claim, phase = RECIPES[key]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out, before, after = [RUNS / f"{stamp}-{key}-{tag}" for tag in ("eval","pre","post")]
    call("evaluate.py","--doctor")
    revision = subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    require(not subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=ROOT), "Commit source changes first")
    try:
        call("profile_token_phases.py", base, "--out", before)
        pre = rank(trace(before))
        write_json(before/"plan.json", dict(revision=revision, claim=claim, target=phase, profile=pre))
        require(pre["decode"]["phases"][phase] >= (93 if key == "norm" else 127), "Phase budget too small")
        call("evaluate.py", candidate, "--baseline", base, "--out", out, "--hypothesis", claim,
             "--board" if args.board else "--fit")
        call("profile_token_phases.py", candidate, "--out", after)
        if args.board:
            compare(out, {role: read_sim(out/"logs"/role/"full.log") for role in ROLES})
        result = audit(key, out, before, after)
        print(result["decision"], flush=True)
        require(result["decision"] == ("board verified" if args.board else "board pending"), "Gate failed")
        print(analyze(after), flush=True)
        return out
    except BaseException as exc:
        before.mkdir(exist_ok=True)
        write_json(before/"failure.json", dict(revision=revision, error=str(exc), run=out.name))
        raise
    finally:
        if args.archive:
            archive(out, before, after)


if __name__ == "__main__":
    main()
