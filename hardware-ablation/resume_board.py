"""Continue a completed evaluation-v1 fit with the original, unmodified board runner."""
import argparse
from datetime import datetime, timezone
import shutil

from eval_board import run_board, detected, parse_board
from evaluate import FIXTURE_HASH, REVISION, ROLES, digest, project, read_sim, require, snapshot, write_csv, write_json
from factory import RUNS, load
from summarize import read_fit


def compare(out, runs):
    pairs = []
    for role in ROLES:
        log = out / "logs" / "board" / f"{role}-readback.log"
        actual = parse_board(log.read_text(errors="replace"))
        for i, request in runs[role][0].items():
            prompt, profile = request["prompt"], request["profile"]
            measured = actual[prompt, profile]
            pairs.append(dict(role=role, request_id=i, prompt=prompt, profile=profile,
                              simulation=request["total_cycles"], fpga=measured,
                              delta=measured-request["total_cycles"]))
    write_csv(out / "hardware.csv", pairs)
    require(len(pairs) == 64 and all(r["delta"] == 0 for r in pairs), "Hardware mismatch")


def stage(source, out, recovery=None):
    manifest = load(source/"manifest.json")
    status = load(source/"status.json")
    require(manifest["schema"] == "tinygpt-eval-v1" and manifest["clock_hz"] == 50000000
            and manifest["fixture_sha256"] == FIXTURE_HASH and manifest["repeats"] == 5, "Not v1")
    require(status["modelsim"] == status["timing"] == "pass", "Need passing v1 fit")
    if recovery is None:
        require(status["result"] == "pass", "Failed run needs verified recovery")
    else:
        receipt = load(recovery/"status.json")
        require(status["board"]=="error" and status["restore"]=="failed or unverified" and
                receipt["parent"]==source.name and receipt["restore"]=="Lab 4 reference verified, Once = 191667 cycles",
                "Restore receipt differs")
        log = (recovery/"logs/readback.log").read_text()
        require(parse_board(log)=={("Once",0):191667} and "PASS 1 FPGA continuations matched" in log,
                "No recovery readback")

    fits = load(source/"quartus.json")
    runs = {}
    (out/"logs").mkdir(parents=True)
    for role in ROLES:
        p = manifest["projects"][role]
        require(snapshot(project(p["name"]),out/role) == p["sha256"], "Build changed")
        logs = source/"logs"/role
        runs[role] = read_sim(logs/"full.log")
        for i in range(1,6):
            once, _ = read_sim(logs/f"repeat-{i}.log", True)
            require(all(runs[role][0][j] == row for j,row in once.items()), "Repeat mismatch")
        fitted = source/role/"inference_output"
        measured = read_fit(fitted)
        require(measured["clock50_pass"] and all(fits[role][k] == v for k,v in measured.items()), "Fit mismatch")
        dest = out/role/"inference_output"
        dest.mkdir()
        shutil.copy2(fitted/f"{REVISION}.sof",dest)
        require(digest(dest/f"{REVISION}.sof") == fits[role]["bitstream_sha256"], "SOF changed")
    write_json(out/"manifest.json",dict(parent=source.name, parent_sha256=digest(source/"manifest.json"),
                                       bitstreams={k:v["bitstream_sha256"] for k,v in fits.items()}))
    return runs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("--board", action="store_true", help="Requires authorization for this session")
    args = parser.parse_args()
    source = (RUNS/args.run).resolve()
    require(source.parent == RUNS.resolve(), "Expected one v1 run name")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = RUNS/f"{stamp}-board"
    out.mkdir()
    print(out, flush=True)
    status = dict(result="running", board="not run")
    write_json(out/"status.json",status)
    try:
        runs = stage(source, out)
        if args.board:
            detected()
            status["board"] = "running"
            write_json(out/"status.json",status)
            run_board(out,runs,status)
            compare(out,runs)
        status["result"] = "pass" if args.board else "preflight only"
    except BaseException as exc:
        status.update(result="fail", error=str(exc))
        raise
    finally:
        write_json(out/"status.json",status)
        print(status)


if __name__ == "__main__":
    main()

