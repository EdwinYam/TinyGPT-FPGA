"""Inventory a pinned Pstack checkout. No third-party code is executed."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys

checks = {
    "Separate RTL, frozen v1, profile, board, archive interfaces": "architect principle-model-the-domain principle-boundary-discipline",
    "One immutable build per hypothesis and one unique directory per run": "principle-make-operations-idempotent principle-sequence-verifiable-units principle-separate-before-serializing-shared-state",
    "Read pre-profile, predict cycles, compare every interval and all five repeats": "benchmark-checklist principle-explain-the-number principle-attack-the-premise",
    "Check signed LUT bypass, first sample, last drain, RAM ports and timing": "blast-radius interrogate principle-fix-root-causes principle-foundational-thinking",
    "Compare removing scan, pipelining LUT, and weighted-V parallelism by phase budget": "principle-exhaust-the-design-space principle-redesign-from-first-principles reframe",
    "Remove redundant reads before adding datapaths; keep one peak comparator": "principle-subtract-before-you-add principle-laziness-protocol",
    "Use factory.py and resume_board.py to make evidence checks executable": "principle-build-the-lever principle-encode-lessons-in-structure no-prose figure-it-out",
    "Golden bytes, cycle accounting, setup and hold, JTAG totals, restore": "principle-prove-it-works principle-test-behavior-not-implementation principle-outcome-oriented-execution",
    "Validate integer cycle counts and exact vector and snapshot identity": "principle-type-system-discipline",
    "Keep raw logs separate from ranked phase totals and verdict": "principle-guard-the-context-window principle-minimize-reader-load show-me-your-work",
    "Profile offline during board setup; never carry consent to another session": "principle-never-block-on-the-human",
    "Report first byte, subsequent tokens and total time separately": "principle-experience-first technical-writing unslop",
    "Review handoff, latest evidence and residual limits": "recall reflect ketchup why how",
    "Existing verification skill retained; contract unchanged": "create-verification-skill maintain-verification-skill",
    "No API migration or repeated agent defect identified": "principle-migrate-callers-then-delete-legacy-apis correct",
    "No formal model or proof requested; v1 is empirical": "create-formal-verification-skill maintain-formal-verification-skill statechart",
    "No agent fan-out or dedicated comment review": "arena swarm no-comments",
    "No persona, setup, video, teaching or prompt rewrite task": "automate-me bro in-your-own-words ketchup-video poteto-help poteto-mode setup-pstack sharpen teach",
    "No UI, TypeScript or explicit TDD request": "make-bot-ui typescript-best-practices tdd",
}
root = Path(sys.argv[1])
revision = subprocess.check_output(["git","-C",root,"rev-parse","HEAD"],text=True).strip()
mapping = {name: action for action, names in checks.items() for name in names.split()}
files = sorted((root/"skills").glob("*/SKILL.md"))
if set(mapping) != {p.parent.name for p in files}:
    raise ValueError("Skill inventory changed, review applicability before updating")
with open("pstack.csv","w",newline="",encoding="utf8") as f:
    w = csv.writer(f)
    w.writerow(["skill","applicability_or_check","revision","sha256"])
    for p in files:
        w.writerow([p.parent.name, mapping[p.parent.name], revision, hashlib.sha256(p.read_bytes()).hexdigest()])
