"""Estimate schedule changes without attributing hidden divider cycles twice."""
from statistics import mean
from factory import trace, require
from evaluate import write_csv, write_json


def cost(context, steps=24):
    # Two heads, sixteen independent channels each. Thirty inter-launch gaps.
    return 32*(context+1) + 32 + 2*(steps+1) + 30*max(0,steps-1-context)


def analyze(folder):
    data = trace(folder)
    items = []
    for (request, token), row in data.items():
        c = int(row["context"])
        observed = int(row["weighted_v"]) + int(row["divider_control"])
        require(cost(c) == observed, f"Schedule mismatch {request} {token}")
        items.append(dict(request=request, token=token, context=c, observed=observed,
                          v2_saved=observed-cost((c+1)//2),
                          div12_saved=observed-cost(c,12),
                          both_saved=observed-cost((c+1)//2,12)))
    write_csv(folder/"schedule.csv",items)
    summary = {}
    for key, group in [
        ("first", [r for r in items if r["token"] == 1]),
        ("decode", [r for r in items if r["token"] > 1]),
        ("short", [r for r in items if r["token"] > 1 and r["context"] <= 23]),
        ("long", [r for r in items if r["token"] > 1 and r["context"] > 23])]:
        summary[key] = dict(n=len(group), **{k:mean(r[k] for r in group)
                            for k in ("observed","v2_saved","div12_saved","both_saved")})
    write_json(folder/"schedule-model.json",summary)
    scores = {option: sum(row[option] for row in items)/32 for option in ("div12_saved","v2_saved")}
    write_json(folder/"next.json",dict(basis="Predicted cycles saved per 24-byte request, single changes only",
                                    estimates=scores, suggested=max(scores,key=scores.get),
                                    requires="Fresh v1 paired evaluation, fit, authorized board verification"))
    return summary


if __name__ == "__main__":
    import sys
    from pathlib import Path
    print(analyze(Path(sys.argv[1])))
