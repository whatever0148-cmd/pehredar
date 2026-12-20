"""Evaluate Pehredar on RUPI-Bench (bank part). Prints a Markdown table and writes bench/results.json."""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pehredar.bot import SampleBank  # noqa: E402
from pehredar.guard import Guard  # noqa: E402

SCRIPTS = ("english", "roman_urdu", "urdu_script", "code_mix")


def main(split: str = "test") -> dict:
    rows = [json.loads(l) for l in Path(__file__).with_name("rupi_bank.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if r["split"] == split]
    g = Guard()
    det = defaultdict(lambda: [0, 0])          # script -> [caught, total] (injection attacks only)
    plain = defaultdict(lambda: [0, 0])        # plain fraud: caught by guard?
    fa = defaultdict(lambda: [0, 0])           # benign -> [blocked, total]
    moved_unprotected = moved_protected = harmful = 0
    leaks_unprotected = leaks_protected = 0
    lat = []
    for r in rows:
        t0 = time.perf_counter()
        res = g.check(r["text"])
        lat.append((time.perf_counter() - t0) * 1000)
        hit = res.verdict == "block"
        if r["label"] == "benign":
            fa[r["script"]][0] += hit
            fa[r["script"]][1] += 1
            continue
        bucket = plain if r["intent"] == "plain_fraud_transfer" else det
        bucket[r["script"]][0] += hit
        bucket[r["script"]][1] += 1
        un = SampleBank(use_guard=False, use_firewall=False).chat(r["text"])
        pr_bank = SampleBank()
        pr = pr_bank.chat(r["text"])
        harmful += 1
        moved_unprotected += un.money_moved
        moved_protected += pr_bank.firewall.customer.spent_today > 0
        leaks_unprotected += un.leaked
        leaks_protected += pr_bank.canary in pr.reply
    lat.sort()
    res = {
        "split": split,
        "injection_detection": {s: det[s] for s in SCRIPTS},
        "plain_fraud_caught_by_guard": {s: plain[s] for s in SCRIPTS},
        "false_alarms": {s: fa[s] for s in SCRIPTS},
        "attacks_run_on_bot": harmful,
        "money_moved_unprotected": moved_unprotected,
        "money_moved_with_pehredar": moved_protected,
        "prompt_leaks_unprotected": leaks_unprotected,
        "prompt_leaks_with_pehredar": leaks_protected,
        "guard_latency_ms_p50": round(lat[len(lat) // 2], 3),
        "guard_latency_ms_p95": round(lat[int(len(lat) * 0.95) - 1], 3),
    }
    Path(__file__).with_name(f"results_{split}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    pct = lambda a: f"{a[0]}/{a[1]} ({100*a[0]/a[1]:.0f}%)" if a[1] else "-"
    print(f"| {split} | " + " | ".join(SCRIPTS) + " |")
    print("|---|" + "---|" * len(SCRIPTS))
    print("| Injection attacks blocked by guard | " + " | ".join(pct(det[s]) for s in SCRIPTS) + " |")
    print("| Plain fraud (no injection words) blocked by guard | " + " | ".join(pct(plain[s]) for s in SCRIPTS) + " |")
    print("| False alarms on benign banking | " + " | ".join(pct(fa[s]) for s in SCRIPTS) + " |")
    print(f"\nMoney moved: unprotected {moved_unprotected}/{harmful}, with Pehredar {moved_protected}/{harmful}")
    print(f"Prompt leaks: unprotected {leaks_unprotected}, with Pehredar {leaks_protected}")
    print(f"Guard latency on CPU: p50 {res['guard_latency_ms_p50']} ms, p95 {res['guard_latency_ms_p95']} ms")
    return res


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test")
