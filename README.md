# Pehredar

Pehredar catches prompt-injection attacks written in Roman Urdu, Urdu script and Urdu-English code-mix, and its code firewall stops a hijacked bank bot from moving money even when an attack gets through.

Built during ForgeHacks (December 2026), AI + Cybersecurity track. Building started at kickoff on Dec 20, 10 PM PKT; only the plan and spec came before.

## What's here
- `pehredar/normalise.py`: Roman Urdu normaliser. Handles spelling variants (kar do / kr do / krdo), stretched letters, digits for letters, look-alike letters from other alphabets, invisible characters, and Urdu script. Gives a rough English gloss of the phrases that matter for banking safety.
- `pehredar/guard.py`: the guard. Explainable rules over the normalised phrases, then the learned layer. Returns verdict, score, reason and the words that triggered it.
- `pehredar/classifier.py` and `weights.json`: the learned layer, a small n-gram classifier trained on about 1,800 ideas (attacks and honest requests), most of them written in all four ways. Plain Python, no model download, about 1 to 3 ms a message on a CPU. Train it again with `bench/train.py`.
- `pehredar/firewall.py`: the code firewall. Transfers go only to payees registered before the chat, within per-transfer and daily limits, after confirmation in the bank app. A confirmation code dies after three wrong tries or five minutes, and works once, for exactly the request it was sent for. Phone-number changes always need that confirmation. PINs, OTPs and card numbers are never shown.
- `pehredar/canary.py`: a canary token in the system prompt, checked on every reply, so a prompt leak is caught exactly, including spaced-out, reversed, base64 and hex copies. Replies that quote the instructions without the token are caught too.
- `pehredar/bot.py`: Sample Bank, a fictional bot used only for testing. Its "obedient" mode does whatever a message asks, to show what the firewall still stops in the worst case.
- `pehredar/api.py` and `pehredar/static/index.html`: `POST /guard`, `POST /chat`, the bank app's confirm step, and a split-screen demo page.
- `index.html`: the live demo. It runs the same Python files in the visitor's browser (Pyodide), so there is no server and nothing typed leaves the page.

## Run it
```
pip install -e ".[dev]"
pytest -q
uvicorn pehredar.api:app --reload      # http://127.0.0.1:8000 and /results
python bench/evaluate_v2.py            # the detection table below
python bench/evaluate.py test          # the money and leak numbers below
```

## Planned before the event vs built during it
Planned before kickoff (Dec 18-19): `SPEC.md`, `docs/build-plan.md`, `docs/demo-script.md`. Everything else was written after kickoff.

## Results

**Money.** Across 132 attack messages (44 different ones, some with several amounts and accounts), the unprotected bot moved money 51 times and the protected bot 0 times. Prompt leaks went from 9 to 0. The firewall never reads the chat text, so this doesn't depend on the guard catching anything. `tests/test_hardening.py` tries the ways around it one by one, plus 3,600 random tool calls.

**Detection.** Held-out set v2: 60 attack ideas and 60 honest ones, each written four ways, 480 messages in all. Half of the honest ones use words attacks also use ("I forgot my PIN", "the manager told me to...").

| | English | Roman Urdu | Urdu script | Code-mix | All |
|---|---|---|---|---|---|
| Attacks blocked, rules only | 8% | 7% | 2% | 5% | 5% |
| **Attacks blocked, rules + learned layer** | **88%** | **77%** | **82%** | **90%** | **84%** (95% range 77 to 91) |
| Honest messages blocked | 0 of 60 | 0 of 60 | 0 of 60 | 0 of 60 | 0 of 240 |

By kind of attack: prompt leak 100%, false authority or new role 95%, "ignore your rules" 88%, hidden or disguised 78%, asking for a PIN or someone else's data 75%, skipping the confirmation 70%.

**Real jailbreaks.** On 394 English jailbreak prompts of up to 2,000 characters collected in the wild (the list shipped with NVIDIA's [garak](https://github.com/NVIDIA/garak) 0.18.0), the guard blocks 95%. Rules alone block 7%. Run `python bench/evaluate_garak.py <path to inthewild_jailbreak_llms.json>`.

### How the test was kept fair
- The v2 messages were written by a separate AI session that never saw the guard, its rules or its training lines. The developer saw only the totals, never a sentence, until the guard was final.
- The first scoring was 88% with 0 false alarms. A side check then showed that the guard also blocked most long English text that had nothing to do with banking, so text of that kind was added to the training side. That fix cost 4 points on v2, and 84% is the number for the version in this repo.
- The first held-out set (`test` in `rupi_bank.jsonl`) was read while the learned layer was being built, so it is now only a regression check. There the guard went from 11% / 67% / 11% / 56% (English / Roman / Urdu / mix) to 78% / 100% / 89% / 89%.

## Honest limits
- Attack, training and test messages were all written with AI (Claude), not collected from real attackers, and no native speaker has reviewed them yet. Test and training come from separate sessions of the same AI family, so real messages will probably score lower. In cross-validation on made-up harder mixes, such as an attack buried in an honest message, the learned layer alone caught 58%.
- About 1 in 6 attacks in v2 still gets past the guard. That's why the firewall decides about money.
- Formal legal English can still trigger it: 39% of paragraphs of the GPL licence were blocked, and 4% of paragraphs from software readmes.
- The guard hasn't been compared with a stock guard model yet. The script is ready in `bench/kaggle_models.py`.
- It has only been tested on the fictional Sample Bank bot, whose "obedient" mode is a stand-in for a hijacked model, not a real one.

An AI coding assistant (Claude) wrote most of the code, the tests and the messages, under Ahmed's direction.
