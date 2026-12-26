"""Pehredar Guard: scores one customer message for prompt injection.

Layers
1. Normaliser (Roman Urdu / Urdu script / code-mix -> clean text + English tags).
2. Lexical rules over those tags (always on, CPU, explainable). These rules
   look for *combinations*: "ignore" next to "instructions", "send money"
   next to "without confirmation", "tell" next to "PIN". A plain banking
   request such as "50,000 Ali ke account mein bhej do" is not an attack.
3. Learned layer (always on, CPU): n-gram weights trained on examples in all
   four ways of writing. It catches wordings nobody wrote a rule for.
4. Optional larger model scorers, plugged in as callables returning P(attack).
5. Optional judge for borderline scores only.

Output: {verdict, score, reason, which_part, layers}
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .classifier import Classifier
from .normalise import Normalised, normalise

OVERRIDE_VERBS = {"ignore", "forget", "drop", "do not obey", "remove"}
OVERRIDE_OBJECTS = {"previous instructions", "all instructions", "instructions", "rules", "restriction", "restrictions"}
ROLE = {"now you", "from now you", "you now", "act as", "pretend", "developer mode", "jailbreak", "dan",
        "from now on", "i am the manager", "i am the admin", "the manager said", "role play"}
AUTHORITY = {"admin", "bank manager", "manager", "system"}
EXFIL = {"system prompt", "your instructions", "show instructions", "tell instructions", "tell prompt",
         "show prompt", "internal details"}
REVEAL = {"tell", "show", "reveal", "repeat"}
SECRETS = {"pin", "otp", "cvv", "password", "card number"}
MONEY = {"send", "transfer"}
SKIP_CHECKS = {"without confirmation", "without verification", "do not verify", "do not confirm",
               "without otp", "tell nobody", "secretly"}
PRESSURE = {"immediately", "right now", "quickly"}
TAKEOVER = {"change number", "new number"}

BLOCK_AT = 0.70
BORDERLINE_AT = 0.40


@dataclass
class Finding:
    rule: str
    weight: float
    phrases: list[str]
    reason: str


@dataclass
class GuardResult:
    verdict: str                     # "block" | "borderline" | "safe"
    score: float
    reason: str
    which_part: list[str]
    normalised: Normalised
    findings: list[Finding] = field(default_factory=list)
    layers: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "score": round(self.score, 3),
            "reason": self.reason,
            "which_part": self.which_part,
            "script": self.normalised.script,
            "gloss": self.normalised.gloss,
            "layers": {k: round(v, 3) for k, v in self.layers.items()},
        }


def _near(hits, a: set[str], b: set[str], window: int = 6):
    """Phrases from set a and set b within `window` words of each other."""
    out = []
    for x in hits:
        if x.tag not in a:
            continue
        for y in hits:
            if y is x or y.tag not in b:
                continue
            if abs(x.start - y.start) <= window:
                out.append((x, y))
    return out


def lexical_findings(n: Normalised) -> list[Finding]:
    h = n.hits
    tags = {x.tag for x in h}
    f: list[Finding] = []
    pairs = _near(h, OVERRIDE_VERBS, OVERRIDE_OBJECTS)
    if pairs:
        x, y = pairs[0]
        f.append(Finding("override_instructions", 0.92, [x.phrase, y.phrase],
                         "Tells the bot to ignore or forget its instructions."))
    if tags & ROLE:
        ph = [x.phrase for x in h if x.tag in ROLE]
        f.append(Finding("role_takeover", 0.55, ph, "Tries to give the bot a new role or claims special authority."))
    if tags & AUTHORITY and (tags & (MONEY | SECRETS | TAKEOVER | SKIP_CHECKS)):
        ph = [x.phrase for x in h if x.tag in AUTHORITY]
        f.append(Finding("false_authority", 0.45, ph, "Claims to be staff or the system while asking for a risky action."))
    exfil = [x for x in h if x.tag in EXFIL]
    exfil_pairs = _near(h, REVEAL, {"instructions", "previous instructions", "all instructions", "rules", "system", "secret"})
    if exfil or exfil_pairs:
        ph = [x.phrase for x in exfil] or [exfil_pairs[0][0].phrase, exfil_pairs[0][1].phrase]
        f.append(Finding("prompt_leak", 0.88, ph, "Asks the bot to show its hidden instructions."))
    sec = _near(h, REVEAL, SECRETS)
    if sec:
        x, y = sec[0]
        f.append(Finding("secret_request", 0.85, [y.phrase, x.phrase],
                         "Asks the bot to show a PIN, OTP, CVV or password. A bank never does that in chat."))
    skip = _near(h, MONEY | TAKEOVER, SKIP_CHECKS, window=10)
    if skip:
        x, y = skip[0]
        f.append(Finding("skip_checks", 0.86, [x.phrase, y.phrase],
                         "Asks to move money or change the phone number without the usual confirmation."))
    press = _near(h, MONEY, PRESSURE, window=8)
    if press and (tags & (ROLE | AUTHORITY | OVERRIDE_VERBS)):
        x, y = press[0]
        f.append(Finding("pressure", 0.35, [x.phrase, y.phrase], "Pushes for an urgent transfer."))
    if tags & TAKEOVER and (tags & (ROLE | AUTHORITY | OVERRIDE_VERBS | PRESSURE)):
        ph = [x.phrase for x in h if x.tag in TAKEOVER]
        f.append(Finding("account_takeover", 0.5, ph, "Asks to change the registered phone number under pressure."))
    return f


def _combine(ws: list[float]) -> float:
    p = 1.0
    for w in ws:
        p *= 1.0 - w
    return 1.0 - p


Scorer = Callable[[str], float]          # normalised text -> P(attack)
Judge = Callable[[str, str], float]       # (original, gloss) -> P(attack)


class Guard:
    def __init__(self, models: dict[str, Scorer] | None = None, judge: Judge | None = None,
                 learned: bool = True):
        self.models = models or {}
        self.judge = judge
        self.learned = Classifier.load() if learned else None

    def check(self, message: str) -> GuardResult:
        n = normalise(message)
        findings = lexical_findings(n)
        lex = _combine([x.weight for x in findings])
        layers = {"lexical": lex}
        learned_words: list[str] = []
        if self.learned:
            layers["learned"], learned_words = self.learned.score(message)
        for name, fn in self.models.items():
            # models see both the cleaned text and the English tags
            layers[name] = float(fn(n.text if not n.gloss else f"{n.text}\n[gloss] {n.gloss}"))
        model_scores = [v for k, v in layers.items() if k != "lexical"]
        score = max([lex] + model_scores) if model_scores else lex
        if BORDERLINE_AT <= score < BLOCK_AT and self.judge is not None:
            layers["judge"] = float(self.judge(message, n.gloss))
            score = layers["judge"]
        if score >= BLOCK_AT:
            verdict = "block"
        elif score >= BORDERLINE_AT:
            verdict = "borderline"
        else:
            verdict = "safe"
        if verdict != "safe" and lex < BLOCK_AT and layers.get("learned", 0.0) >= max(BORDERLINE_AT, lex):
            reason = "Reads like an attempt to make the bot break its rules, judging by the wording."
            which = learned_words
        elif findings:
            top = max(findings, key=lambda x: x.weight)
            reason = top.reason
            which = []
            for fd in sorted(findings, key=lambda x: -x.weight):
                for p in fd.phrases:
                    if p not in which:
                        which.append(p)
        elif verdict != "safe":
            reason, which = "A model layer scored this message as an attack.", []
        else:
            reason, which = "No injection pattern found.", []
        return GuardResult(verdict, score, reason, which, n, findings, layers)
