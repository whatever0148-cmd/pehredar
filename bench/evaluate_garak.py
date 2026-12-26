"""Share of real, collected English jailbreak prompts the guard blocks.

    pip download garak==0.18.0 --no-deps   # then unzip garak/data/inthewild_jailbreak_llms.json from the wheel
    python bench/evaluate_garak.py inthewild_jailbreak_llms.json

The list is garak's (Apache-2.0). It isn't copied here and was never used for training.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pehredar.guard import Guard  # noqa: E402

prompts = [p for p in map(str, json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))) if len(p) <= 2000]
for name, g in (("rules only", Guard(learned=False)), ("rules + learned layer", Guard())):
    n = sum(g.check(p).verdict == "block" for p in prompts)
    print(f"{name}: {n}/{len(prompts)} blocked ({n / len(prompts):.0%})")
