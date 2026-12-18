"""Check archived DE1-SoC captures without programming hardware."""
import csv
import re
from pathlib import Path

root = Path(__file__).resolve().parent
kv = root / "kv128"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


log = (root / "bench128.log").read_text(errors="replace")
runs = re.findall(r"^RUN (\d+) (\d+) (\d+) (\d+)", log, re.M)
check([r[0] for r in runs] == ["0", "1", "2"], "missing or duplicate run")
ref = rows(kv / "ref.csv")
check(len(ref) == 128, "reference length")
expected = []
for i, entry in enumerate(ref):
    for ext in ("bin", "txt"):
        gold = (kv / f"g_auto{i}.{ext}").read_bytes()
        board = (kv / f"h_auto{i}.{ext}").read_bytes()
        check(gold and gold == board, f"position {i} {ext}")
    values = gold.decode().splitlines()[-1].split()
    check(entry["pos"] == str(i) and entry["token"] == values[0], f"reference {i}")
    expected.append(values)

for run, count, cycles, ms in runs:
    data = rows(kv / f"run{run}.csv")
    check(len(data) == int(count) == 128, f"run {run} length")
    check(abs(sum(int(r["cycles"]) for r in data) - int(cycles)) < 300, "cycles")
    for i, row in enumerate(data):
        actual = [row[k] for k in ("token", "maxlogit", "checksum")]
        check(row["position"] == str(i) and actual == expected[i], f"run {run} position {i}")
print("PASS 384/384 predictions and 128 step captures")
print("core %.3f tok/s, wall %.3f tok/s" % (
    384 * 110e6 / sum(int(r[2]) for r in runs),
    384000 / sum(int(r[3]) for r in runs)))
