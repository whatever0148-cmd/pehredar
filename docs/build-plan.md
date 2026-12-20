# Pehredar build plan (written Dec 19 2026, before kickoff; product code starts Dec 20 10 PM PKT)

## Where things run
- This workspace can't reach huggingface.co or archive.ics.uci.edu. So data and model steps run in a free Kaggle notebook in his Dreamer Chrome.
- Checked Dec 19: Kaggle is signed in there as MUHAMMAD AHMED, and phone verification shows Verified (needed for GPU and internet in notebooks).
- Product code (guard package, firewall, demo page, tests) is written here and pushed to whatever0148-cmd/pehredar by a session signed in as that account.

## Order after kickoff (Dec 20 10 PM PKT to Dec 27 10 PM PKT)
1. Day 1 gate (first hours): Kaggle notebook loads deepset/prompt-injections (Apache-2.0) and protectai/deberta-v3-base-prompt-injection-v2; render 100 bank attacks into English, Urdu script, Roman Urdu and code-mix (renderings written by Claude, no paid model); measure the stock guard per script. If there's no Roman Urdu gap, switch the pitch to firewall + canary first, as SPEC.md says.
2. Day 2-3: RUPI-Bench (attacks + benign UCI Roman Urdu comments + benign banking requests), splits, normaliser, Qwen3Guard-Gen-0.6B ensemble on the Kaggle GPU, small fine-tuned classifier.
3. Day 3-4: Code Firewall (registered beneficiaries, per-transfer and daily limits, out-of-chat confirmation, canary token) with unit tests; fictional "Sample Bank" bot.
4. Day 5: demo page (split screen: stock guard vs Pehredar, unguarded vs firewalled bot), free hosting.
5. Day 6: eval table filled with real numbers, README with "planned before / built during", architecture diagram, screenshots.
6. Day 7: video (3 min max) per docs/demo-script.md; ready for his Submit by Dec 27 noon PKT.

## His steps
Video voice or TTS choice, public YouTube upload, Devpost Submit. No money needed.
