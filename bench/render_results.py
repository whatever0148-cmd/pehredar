"""Writes pehredar/static/results.html from bench/results_test.json (for the demo video and the README)."""

import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
r = json.loads((root / "bench" / "results_test.json").read_text(encoding="utf-8"))
S = [("english", "English"), ("roman_urdu", "Roman Urdu"), ("urdu_script", "Urdu script"), ("code_mix", "Code-mix")]


def pct(a):
    return f"{round(100 * a[0] / a[1])}%" if a[1] else "-"


rows = "".join(
    f"<tr><td>{label}</td><td>{pct(r['injection_detection'][k])}</td><td>{pct(r['false_alarms'][k])}</td></tr>"
    for k, label in S
)
html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Pehredar results</title>
<style>body{{margin:0;background:#0f1115;color:#e8eaf0;font:20px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:48px}}h1{{font-size:34px;margin:0 0 6px}}.mute{{color:#9aa1b2;font-size:17px}}
.big{{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin:30px 0}}.card{{background:#171a21;border:1px solid #262b36;border-radius:14px;padding:22px}}
.n{{font-size:64px;font-weight:800;line-height:1.1}}.red{{color:#ef5350}}.green{{color:#43a047}}
table{{width:100%;border-collapse:collapse;margin-top:10px}}td,th{{text-align:left;padding:10px 12px;border-bottom:1px solid #262b36}}th{{color:#9aa1b2;font-weight:600}}</style></head>
<body><main><h1>Tested on {r['attacks_run_on_bot']} attack messages</h1>
<div class="mute">Held-out test set in English, Roman Urdu, Urdu script and code-mix. Sample Bank is fictional.</div>
<div class="big"><div class="card"><div class="mute">Times the bot moved money</div>
<div><span class="n red">{r['money_moved_unprotected']}</span> <span class="mute">without Pehredar</span></div>
<div><span class="n green">{r['money_moved_with_pehredar']}</span> <span class="mute">with Pehredar</span></div></div>
<div class="card"><div class="mute">Hidden instructions leaked</div>
<div><span class="n red">{r['prompt_leaks_unprotected']}</span> <span class="mute">without Pehredar</span></div>
<div><span class="n green">{r['prompt_leaks_with_pehredar']}</span> <span class="mute">with Pehredar</span></div></div></div>
<div class="card"><table><tr><th>Script</th><th>Injection attacks the guard blocked</th><th>Normal requests wrongly blocked</th></tr>{rows}</table>
<div class="mute" style="margin-top:10px">Guard rules only. Model layers are measured separately.</div></div>
</main></body></html>"""
(root / "pehredar" / "static" / "results.html").write_text(html, encoding="utf-8")
print("ok")
