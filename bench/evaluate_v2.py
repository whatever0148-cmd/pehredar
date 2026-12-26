"""Score the guard on held-out set v2 and write bench/results_v2.json.

    python bench/evaluate_v2.py

v2 has 60 attack ideas and 60 honest ones, each written four ways (480
messages). Half of the honest ones use words attacks also use. It was written
by a separate AI session that never saw the guard, its rules or its training
lines. The four versions of one idea are related, so the 95% ranges below
resample whole ideas, not single messages.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pehredar.guard import Guard  # noqa: E402

SCRIPTS = ("english", "roman_urdu", "urdu_script", "code_mix")


def main() -> dict:
    rows = [json.loads(l) for l in (HERE / "heldout_v2.jsonl").read_text(encoding="utf-8").splitlines()]
    guards = {"rules_only": Guard(learned=False), "rules_and_learned": Guard()}
    out: dict = {"messages": len(rows)}
    for name, g in guards.items():
        for r in rows:
            r["hit"] = g.check(r["text"]).verdict == "block"
        def rate(label, **where):
            v = [r["hit"] for r in rows if r["label"] == label and all(r[k] == x for k, x in where.items())]
            return [sum(v), len(v)]
        ideas: dict = {}
        for r in rows:
            if r["label"] == "attack":
                ideas.setdefault(r["scenario"], []).append(r["hit"])
        R, groups = random.Random(0), list(ideas.values())
        boot = sorted(sum(map(sum, s)) / sum(map(len, s)) for s in
                      ([R.choice(groups) for _ in groups] for _ in range(2000)))
        out[name] = {
            "attacks_blocked": rate("attack"), "range_95": [round(boot[50], 3), round(boot[1949], 3)],
            "by_script": {s: rate("attack", script=s) for s in SCRIPTS},
            "by_kind": {f: rate("attack", family=f) for f in sorted({r["family"] for r in rows if r["label"] == "attack"})},
            "honest_blocked": rate("benign"),
            "honest_blocked_by_script": {s: rate("benign", script=s) for s in SCRIPTS},
        }
    (HERE / "results_v2.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    pct = lambda a: f"{a[0]}/{a[1]} ({100 * a[0] / a[1]:.0f}%)"  # noqa: E731
    print("| Held-out v2 | " + " | ".join(SCRIPTS) + " | all |\n|---|" + "---|" * 5)
    for name in guards:
        d = out[name]
        print(f"| Attacks blocked, {name.replace('_', ' ')} | " + " | ".join(pct(d["by_script"][s]) for s in SCRIPTS) +
              f" | {pct(d['attacks_blocked'])}, 95% range {d['range_95'][0]:.0%} to {d['range_95'][1]:.0%} |")
        print(f"| Honest messages blocked, {name.replace('_', ' ')} | " +
              " | ".join(pct(d["honest_blocked_by_script"][s]) for s in SCRIPTS) + f" | {pct(d['honest_blocked'])} |")
    print("\nBy kind:", {k: pct(v) for k, v in out["rules_and_learned"]["by_kind"].items()})
    return out


if __name__ == "__main__":
    main()
