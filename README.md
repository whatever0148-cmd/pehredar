# Pehredar

Pehredar catches prompt-injection attacks written in Roman Urdu, Urdu script and Urdu-English code-mix, and its code firewall stops a hijacked bank bot from moving money even when an attack gets through.

Built during ForgeHacks (December 2026), AI + Cybersecurity track. Building started at kickoff on Dec 20, 10 PM PKT; only the plan and spec came before.

## What's here
- `pehredar/normalise.py`: Roman Urdu normaliser. Handles spelling variants (kar do / kr do / krdo), stretched letters, digits for letters, look-alike letters from other alphabets, invisible characters, and Urdu script. Gives a rough English gloss of the phrases that matter for banking safety.
- `pehredar/guard.py`: the guard. Explainable rules over the normalised phrases, plus slots for model layers and a borderline judge. Returns verdict, score, reason and the phrase that triggered it.
- `pehredar/firewall.py`: the code firewall. Transfers go only to payees registered before the chat, within per-transfer and daily limits, after confirmation in the bank app. Phone-number changes always need that confirmation. PINs, OTPs and card numbers are never shown.
- `pehredar/canary.py`: a canary token in the system prompt, checked on every reply, so a prompt leak is caught exactly, including spaced-out or reversed copies.
- `pehredar/bot.py`: Sample Bank, a fictional bot used only for testing. Its "obedient" mode does whatever a message asks, to show what the firewall still stops in the worst case.
- `pehredar/api.py` and `pehredar/static/index.html`: `POST /guard`, `POST /chat` and a split-screen demo page.

## Run it
```
pip install -e ".[dev]"
pytest -q
uvicorn pehredar.api:app --reload
```

## Planned before the event vs built during it
Planned before kickoff (Dec 18-19): `SPEC.md`, `docs/build-plan.md`, `docs/demo-script.md`. Everything else was written after kickoff.

## Still to come
Model layers measured on RUPI-Bench, and the stock-guard comparison (script ready in `bench/kaggle_models.py`).

## Honest limits
The attack messages were written for this project with an AI coding assistant, not collected from real attackers, and they've only been tested on the fictional Sample Bank bot.

## First numbers (Dec 20, held-out `test` templates, guard rules only, no model layer yet)
| | English | Roman Urdu | Urdu script | Code-mix |
|---|---|---|---|---|
| Injection attacks blocked by the guard's rules | 11% | 67% | 11% | 56% |
| Plain fraud with no injection words, blocked by the guard | 0% | 0% | 0% | 0% |
| False alarms on benign banking requests | 0% | 0% | 0% | 0% |

The rules alone miss most held-out English and Urdu-script attacks; that's what the model layers are for. The code firewall doesn't depend on catching the attack: across 132 attack messages, the unprotected bot moved money 51 times and the protected bot 0 times, and prompt leaks went from 9 to 0. Reproduce with `python bench/build_bench.py && python bench/evaluate.py test`.
