"""Consolidate v1 measurements, keeping FPGA totals separate from RTL intervals."""
import argparse
from statistics import mean

from evaluate import ROLES, digest, read_sim, require, write_csv, write_json
from factory import RUNS, load, rows
from resume_board import compare


def summarize(out, continuation=None):
    audit = load(out/"audit.json")
    manifest = load(out/"manifest.json")
    fits = load(out/"quartus.json")
    status = load(out/"status.json")
    board = continuation or out
    hw = load(board/"status.json")
    require(status["result"] == status["timing"] == status["modelsim"] == "pass", "Not a passing fit")
    require(audit["attributed_intervals"] == 768 and audit["status"] == status, "Incomplete audit")
    require(hw["board"] == hw["result"] == "pass" and hw["restore"] == "Lab 4 reference verified, Once = 191667 cycles",
            "Board or restoration not verified")
    if continuation:
        link = load(board/"manifest.json")
        require(link["parent"] == out.name and link["parent_sha256"] == digest(out/"manifest.json")
                and link["bitstreams"] == {k:v["bitstream_sha256"] for k,v in fits.items()}, "Wrong board parent")
    runs = {role:read_sim(out/"logs"/role/"full.log") for role in ROLES}
    compare(board,runs)
    totals = rows(board/"hardware.csv")
    result = []
    for role in ROLES:
        f = fits[role]
        r = audit[role]
        values = [int(i["fpga"]) for i in totals if i["role"] == role]
        result.append(dict(build=manifest["projects"][role]["name"], eval=out.name, hardware=board.name,
                           first_mean=r["ranking"]["first"]["cycles"], decode_mean=r["ranking"]["decode"]["cycles"],
                           fpga_total_mean=mean(values), fpga_once=values[0], alm=f["alm"], dsp=f["dsp"], m10k=f["m10k"],
                           setup=f["worst_setup_slack_ns"], hold=f["worst_hold_slack_ns"], fmax=f["fmax_slow_85c_mhz"]))
    return result


def consolidate(inputs, dest):
    summary = []
    previous = None
    for out, board in inputs:
        manifest = load(out/"manifest.json")
        pair = summarize(out, board)
        if previous is not None:
            require(previous == manifest["projects"]["baseline"]["sha256"], "Chain changed inputs")
            require(all(pair[0][k] == summary[-1][k] for k in ("first_mean","decode_mean","fpga_total_mean","fpga_once")),
                    "Comparator changed performance")
        else:
            summary.append(pair[0])
        previous = manifest["projects"]["candidate"]["sha256"]
        summary.append(pair[1])
    write_csv(dest/"ladder.csv",summary)
    start, end = inputs[0][0], inputs[-1][0]
    before = read_sim(start/"logs/baseline/full.log")[0]
    after = read_sim(end/"logs/candidate/full.log")[0]
    reduction = [100*(1-after[i]["total_cycles"]/r["total_cycles"]) for i,r in before.items()]
    write_json(dest/"ladder.json",dict(paired_total_pct=mean(reduction), min_pct=min(reduction), max_pct=max(reduction),
                                     first_mean_pct=100*(1-summary[-1]["first_mean"]/summary[0]["first_mean"]),
                                     decode_saved=summary[0]["decode_mean"]-summary[-1]["decode_mean"],
                                     fpga_requests_checked=64*len(inputs)))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", nargs="+", help="v1 directory names in order, optionally NAME+BOARD_CONTINUATION")
    args = parser.parse_args()
    pairs = []
    for item in args.runs:
        run, _, board = item.partition("+")
        pairs.append((RUNS/run, RUNS/board if board else None))
    for row in consolidate(pairs,pairs[-1][0]):
        print(row)
