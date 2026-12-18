"""Repeat both hardware roles after an independently verified recovery."""
import argparse
import shutil
from datetime import datetime,timezone
from eval_board import run_board
from evaluate import ROLES, report, write_json, require, digest
from factory import RUNS, load, rows, archive
from resume_board import stage, compare


def retry(source,recovery):
    out = RUNS/datetime.now(timezone.utc).strftime("retry-%Y%m%dT%H%M%S%fZ")
    out.mkdir()
    print(out,flush=True)
    runs = stage(source,out,recovery)
    (out/"manifest.json").rename(out/"parent.json")
    manifest=load(source/"manifest.json")
    manifest.update(resumed_from=source.name,recovery=recovery.name,recovery_sha256=digest(recovery/"status.json"),
                    board_retry_utc=datetime.now(timezone.utc).isoformat())
    manifest["hypothesis"] += " Recheck both hardware images with original v1 simulation and fit evidence from "+source.name+"."
    write_json(out/"manifest.json",manifest)
    for path in source.glob("*.csv"):
        if path.name!="hardware.csv":
            shutil.copy2(path,out)
    shutil.copy2(source/"quartus.json",out)
    for role in ROLES:
        shutil.copytree(source/"logs"/role,out/"logs"/role)
        for p in (source/role/"inference_output").glob("*"):
            if p.name.endswith((".fit.summary",".sta.summary",".sta.rpt",".fit.rpt")):
                shutil.copy2(p,out/role/"inference_output")
    status=dict(modelsim="pass",timing="pass",board="running",result="running")
    write_json(out/"status.json",status)
    try:
        run_board(out,runs,status)
        compare(out,runs)
        status["result"]="pass"
    except BaseException as exc:
        status.update(board="error",result="fail",error=str(exc))
        raise
    finally:
        write_json(out/"status.json",status)
        report(out,manifest,runs,[dict(role=r["role"],total_cycles=int(r["total_cycles"])) for r in rows(out/"repeats.csv")],
               [dict(total_reduction_pct=float(r["total_reduction_pct"])) for r in rows(out/"comparison.csv")],load(out/"quartus.json"),status)
        archive(out)
        print(status)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("parent")
    p.add_argument("recovery")
    p.add_argument("--board",action="store_true",required=True)
    args=p.parse_args()
    source,recovery=[(RUNS/n).resolve() for n in (args.parent,args.recovery)]
    require(source.parent==recovery.parent==RUNS.resolve(),"Choose direct run names")
    retry(source,recovery)
