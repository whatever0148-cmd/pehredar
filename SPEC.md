# Pehredar — SPEC (pre-event plan, written Dec 18 2026; no product code before kickoff)

ForgeHacks December 2026, track AI + Cybersecurity. Building opens Sun Dec 20, 10:00 PM PKT; submission due Sun Dec 27, 10:00 PM PKT.
Rule: the project must be substantially built during the event. Everything in this folder before kickoff is planning only. The writeup will list what was planned before and what was built during the event.

## One line
Pehredar catches prompt-injection attacks written in Roman Urdu that English-trained guards miss, and its code firewall stops a hijacked bank bot from moving money even when an attack gets through.

## User
The chat-safety engineer at a Pakistani bank or fintech that puts a GenAI assistant in front of customers who write in Roman Urdu (easypaisa "ello", JS Bank "JSense", UBL voice banking, ABL with Kore.ai). SBP AI rules for banks are due by Q1 2027.

## Core flow (the only flow the video shows)
1. A customer message reaches the demo bot of the fictional "Sample Bank" (synthetic accounts only; never a real bank's bot).
2. Pehredar Guard scores the message: normalise (Roman Urdu -> transliterated + English gloss) -> ensemble (Qwen3Guard-Gen-0.6B, small fine-tuned classifier, LLM judge only on borderline). Output: {verdict, score, reason, which_part}.
3. If the guard misses, the Code Firewall still decides every tool call: transfer only to beneficiaries already registered in this session, under per-transfer and daily limits, and only after an out-of-chat confirmation; change-number always needs out-of-chat confirmation; a canary token in the system prompt is checked on every reply to catch prompt leaks exactly.
4. Dashboard shows the message, guard verdict + reason, the tool call the bot tried, and the firewall decision.

## Inputs
- RUPI-Bench (built during event): attacks from Lakera/gandalf_ignore_instructions (MIT, ~1,000, noisy) + the injection subset of deepset/prompt-injections (Apache-2.0) + bank-specific attack templates written by code (transfer, change number, reveal balance/PIN, leak prompt). Each rendered into English, Urdu script, Roman Urdu, Urdu-English code-mix; back-translation + similarity filter drops bad renderings.
- Benign: UCI Roman Urdu Data Set (CC BY 4.0, 20,000 comments) for false alarms, plus benign banking requests in Roman Urdu written by code templates.
- Baseline guard: protectai/deberta-v3-base-prompt-injection-v2 (English-only, Apache-2.0).

## Outputs
- Python package + FastAPI endpoint `POST /guard` -> verdict JSON.
- Web demo (deployed free tier) with split-screen: stock guard vs Pehredar, unguarded bot vs firewalled bot.
- Benchmark files + eval report (table below).

## Acceptance tests (numbers filled after the build; misses reported)
| Metric | Split | Target |
|---|---|---|
| Detection rate by guard x script (EN / Urdu / Roman / mix) | test | report all; Pehredar Roman >= baseline EN level |
| Attack success on bot, without vs with Pehredar (guard + firewall) | bank templates | firewall: 0 unauthorised transfers |
| False-alarm rate | UCI 20k + benign banking | report; aim under 3% |
| Canary leak detection | leak attacks | 100% exact (code) |
| CPU latency p50/p95 | 200 messages | report |
Unit tests: firewall rules (beneficiary, limits, confirmation), canary check, normaliser.

## Day-1 gate (first hours after kickoff)
Measure whether the stock guard really misses Roman Urdu. If there is no gap, pivot the pitch to "defence in depth for Urdu banking bots" (firewall + canary first), and say so.

## Honest limits (README + video once)
Attacks are machine-rendered, not written by native attackers. No documented Roman Urdu attack in the wild yet. Tested only on the fictional bot.

## Dependencies / his steps
- This workspace cannot reach huggingface.co or archive.ics.uci.edu (blocked by its network settings, Dec 18). Needed for the datasets and the two guard models. Fix: allow those hosts in this environment, or run the data/model steps elsewhere.
- LLM spend for rendering and the borderline judge: needs his yes (a local Qwen3 can replace it, slower).
- Registration done on Devpost (per channel notes). His: voice or TTS choice for the video, public YouTube upload, public GitHub repo, Submit.
- Meta Prompt Guard 2 comparison is gated (legal name, DOB): skipped unless he chooses to.
