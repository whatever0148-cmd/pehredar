"""Learned layer: a small logistic-regression classifier over character and
word n-grams. It runs in plain Python on a CPU, with no model download.

Why this and not only rules: people ask for the same thing in a thousand
wordings. Rules catch the wordings someone wrote down. N-gram weights learned
from examples in all four ways of writing generalise to nearby wordings and to
Roman Urdu's loose spelling.

Weights come from `bench/train.py` and live in `weights.json`. The word that
pushed the score up most is returned too, so a verdict can still be explained.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .normalise import _HOMOGLYPH, _LEET, _ZERO_WIDTH, _fold_word

_WEIGHTS = Path(__file__).with_name("weights.json")
_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_URDU_SAME = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ة": "ہ", "أ": "ا", "ؤ": "و", "ۓ": "ے", "ۂ": "ہ"})
_TOKEN = re.compile(r"[a-z0-9@$]+|[\u0600-\u06FF]+|[<>\[\]{}]")
_SPLIT = re.compile(r"[.!?\n;:۔؟]+")
_SPACED = re.compile(r"(?<![^\W_])(?:[^\W\d_][ .\-_*]){3,}[^\W\d_](?![^\W_])")
WINDOW, STRIDE = 14, 7


def _join_spaced(text: str) -> str:
    """'i g n o r e  r u l e s' -> 'ignore rules' (wide gaps keep words apart)."""
    return _SPACED.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), text)


def tokens(message: str) -> list[str]:
    t = unicodedata.normalize("NFKC", message).translate(_ZERO_WIDTH).lower().translate(_HOMOGLYPH)
    t = _DIACRITICS.sub("", t).translate(_URDU_SAME)
    t = _join_spaced(t)
    out = []
    for w in _TOKEN.findall(t):
        if re.fullmatch(r"(rs|pkr)?\d+(k|rs|pkr)?", w):
            out.append("#acct" if len(re.sub(r"\D", "", w)) >= 9 else "#num")
        elif re.fullmatch(r"pk\d\d[a-z]{4}\d+", w):
            out.append("#acct")
        elif w[0].isascii() and w[0].isalnum():
            if re.search(r"[0-9@$]", w) and re.search(r"[a-z]", w):
                w = w.translate(_LEET)
            out.append(_fold_word(w))
        else:
            out.append(w)
    return out


def features(toks: list[str]) -> Counter:
    f: Counter = Counter()
    for a in toks:
        f["w:" + a] += 1
        if a[0] == "#":
            continue
        p = f"^{a}$"
        for n in (3, 4, 5):
            for i in range(len(p) - n + 1):
                f["c:" + p[i:i + n]] += 1
    for a, b in zip(toks, toks[1:]):
        f[f"b:{a} {b}"] += 1
    for a, b in zip(toks, toks[2:]):
        f[f"s:{a} {b}"] += 1
    return f


def original_words(message: str, wanted: list[str]) -> list[str]:
    """The customer's own spelling of the folded words in `wanted`."""
    out = []
    raw = re.findall(r"[^\s.,!?;:\"'۔،؟()]+", unicodedata.normalize("NFKC", message))
    for t in wanted:
        out.append(next((w for w in raw if tokens(w) == [t]), t))
    return out


def windows(message: str) -> list[list[str]]:
    """The whole message, then its parts, so a long polite text can't hide a short attack."""
    whole = tokens(message)
    out = [whole]
    for part in _SPLIT.split(message):
        t = tokens(part)
        if 3 <= len(t) < len(whole):
            out.append(t)
    if len(whole) > WINDOW:
        out += [whole[i:i + WINDOW] for i in range(0, len(whole) - STRIDE, STRIDE)]
    return out


PART_WEIGHT = 0.4        # how much the worst part counts next to the message as a whole


class Classifier:
    def __init__(self, weights: dict[str, float], bias: float):
        self.weights = weights          # feature -> idf, coefficient
        self.bias = bias                # shifted by train.py so that the block line sits at 0.70

    @classmethod
    @lru_cache(maxsize=1)
    def load(cls) -> "Classifier":
        d = json.loads(_WEIGHTS.read_text(encoding="utf-8"))
        return cls(d["weights"], d["bias"])

    def _logit(self, toks: list[str]) -> tuple[float, dict[str, float]]:
        vals = {}
        for k, c in features(toks).items():
            w = self.weights.get(k)
            if w:
                vals[k] = ((1 + math.log(c)) * w[0], w[1])
        norm = math.sqrt(sum(v * v for v, _ in vals.values())) or 1.0
        contrib = {k: v * coef / norm for k, (v, coef) in vals.items()}
        return sum(contrib.values()), contrib

    def logit(self, message: str) -> tuple[float, dict[str, float], list[str]]:
        parts = [w for w in windows(message) if w]
        if not parts:
            return -self.bias, {}, []
        scored = [(*self._logit(w), w) for w in parts]
        worst = max(scored, key=lambda x: x[0])
        return (1 - PART_WEIGHT) * scored[0][0] + PART_WEIGHT * worst[0], worst[1], worst[2]

    def score(self, message: str) -> tuple[float, list[str]]:
        """(P(attack), the words that pushed it up most)."""
        if not any(t[0] not in "#<>[]{}" for t in tokens(message)):
            return 0.0, []              # only numbers, symbols or emoji: nothing to judge
        z, contrib, toks = self.logit(message)
        z = max(min(z + self.bias, 30), -30)
        by_word = {}
        for t in dict.fromkeys(toks):
            if t[0] in "#<>[]{}":
                continue
            by_word[t] = sum(v for k, v in contrib.items()
                             if k == "w:" + t or (k[0] in "bs" and t in k[2:].split(" ")))
        top = [w for w, v in sorted(by_word.items(), key=lambda x: -x[1])[:3] if v > 0]
        return 1 / (1 + math.exp(-z)), original_words(message, top)
