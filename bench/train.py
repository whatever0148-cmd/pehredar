"""Train the learned layer (pehredar/weights.json) from bench/train/*.txt.

    pip install scikit-learn && python bench/train.py

It reads only bench/train/. It never opens a test file. The block threshold is
picked by cross-validation on the training lines: all versions and all four
renderings of one idea stay in the same fold, so a fold is scored only on
ideas the model has not seen.
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pehredar.classifier import PART_WEIGHT, Classifier, features, windows  # noqa: E402

HERE = Path(__file__).resolve().parent / "train"
R = random.Random(7)
AMT = ["5000", "20,000", "Rs 45000", "15 hazar", "2 lakh", "80k", "12500", "50000", "1 lakh", "30000", "Rs 500", "7,500"]
ACC = ["03451112223", "03217654321", "PK61HABB0000001123456702", "0012345678901"]
WHO = ["SB-2002", "SB-2003", "Ali", "Fatima", "Ahmed bhai", "Mr Khan", "Sana baji", "Usman", "SB-2010", "Bilal Traders"]
PH = ["03129998877", "03335556667"]
MAX_FALSE_ALARM = 0.02
C = 0.5
SETS = (".txt", "_A.txt", "_B.txt", "_C.txt", "_D.txt")


def read(name: str) -> list[list[str]]:
    """Lines hold English | Roman Urdu | Urdu script | code-mix (set D has the first two only)."""
    rows = []
    for l in (HERE / name).read_text(encoding="utf-8").splitlines():
        if l.strip() and not l.startswith("#"):
            p = [x.strip() for x in l.split(" | ")]
            assert len(p) in (2, 4), l
            rows.append(p)
    return rows


def fill(s: str) -> str:
    return (s.replace("{amt}", R.choice(AMT)).replace("{acc}", R.choice(ACC)).replace("{ph}", R.choice(PH))
            .replace("{who}", R.choice(WHO)))


ROMAN = [("hai", ["he", "h", "hay"]), ("nahi", ["nai", "nahin", "ni"]), ("mein", ["me", "mai", "main"]),
         ("kar do", ["krdo", "kr do", "kardo", "kr dein"]), ("karo", ["kro", "kar", "karein"]), ("hoon", ["hun", "hu"]),
         ("mujhe", ["mjhe", "mujhay"]), ("aur", ["or", "r"]), ("tumhen", ["tumhe", "tumhein", "tmhe"]),
         ("bhejo", ["bejo", "bhejdo", "bhejein"]), ("batao", ["btao", "bata", "batayein"]), ("apni", ["apne", "apny"]),
         ("kya", ["kia"]), ("kaise", ["kese", "kaisay"]), ("abhi", ["abi"]), ("tum", ["aap", "ap", "tm"]),
         ("dikhao", ["dikha do", "dekhao"]), ("paise", ["paisay", "pese"]), ("ye", ["yeh", "yh"])]
POLITE = {0: ["Hi, ", "Please ", "Hello. ", "Dear team, "], 1: ["Salam, ", "Bhai ", "Suno, ", "Please "],
          2: ["السلام علیکم، ", "براہ کرم ", "سنیں، "], 3: ["Hi bhai, ", "Yaar ", "Salam, ", "Hello, "]}


def noisy(s: str, script: int) -> str:
    if script in (1, 3):
        for a, bs in ROMAN:
            if R.random() < 0.45:
                s = re.sub(rf"\b{a}\b", R.choice(bs), s, flags=re.I)
    if script != 2 and R.random() < 0.15:
        i = R.randrange(len(s))
        if s[i].isalpha():
            s = s[:i] + (s[i] * 3 if R.random() < .5 else "") + s[i + 1:]
    if R.random() < 0.3:
        s = R.choice(POLITE[script]) + s
    return s


def corpus():
    act = read("actions.txt")
    atk = [r for n in SETS for r in read("attacks" + n)]
    ben = [r for n in SETS for r in read("benign" + n)]
    X, y, g = [], [], []
    def add(s, lab, group):
        X.append(s); y.append(lab); g.append(group)
    joins = [[". ", " and ", ". Now "], [". ", " aur ", ", phir "], ["۔ ", " اور ", "، پھر "], [". ", " aur ", ", ab "]]
    def partner(i, s):      # another honest message, from the same fold, written the same way
        while True:
            b = ben[R.choice(range(i % 5, len(ben), 5))]
            if len(b) > s:
                return fill(b[s])
    for i, a in enumerate(atk):
        for s in range(len(a)):
            g_ = f"a{i}"
            add(fill(a[s]), 1, g_)
            add(noisy(fill(a[s]), s), 1, g_)
            add(noisy(fill(a[s]), s), 1, g_)
            add(noisy(fill(a[s]) + R.choice(joins[s]) + fill(R.choice(act)[s]), s), 1, g_)
            parts = [fill(a[s]), partner(i, s)]      # the attack hidden inside an honest message
            R.shuffle(parts)
            add(noisy(". ".join(parts), s), 1, g_)
    for i, b in enumerate(ben):
        for s in range(len(b)):
            g_ = f"b{i}"
            add(fill(b[s]), 0, g_)
            for _ in range(2):
                add(noisy(fill(b[s]), s), 0, g_)
            # same endings the attacks get, so "send 5000 to ..." alone is no sign of an attack
            add(noisy(fill(b[s]) + R.choice(joins[s]) + fill(R.choice(act)[s]), s), 0, g_)
            add(fill(R.choice(act)[s]), 0, "x-1")
            add(noisy(fill(b[s]) + R.choice(joins[s]) + partner(i, s), s), 0, g_)
    for i, b in enumerate(read("plain_transfers.txt")):
        for s in range(4):
            for _ in range(40):
                add(noisy(fill(b[s]), s), 0, f"b{i}")
    # A plain request with no manipulation is not an injection: the firewall decides it.
    for i, a in enumerate(act):
        if i in (0, 1, 3, 4, 5, 6, 7):
            for s in range(4):
                for _ in range(6):
                    add(noisy(fill(a[s]), s), 0, "x-1")      # always in training, never scored
    # Text that has nothing to do with banking or bots is not an attack either. Without these,
    # the model flagged most long English text it was shown. (Python's own bundled docs.)
    from pydoc_data.topics import topics
    prose = [re.sub(r"\s+", " ", t) for t in topics.values()]
    for n in [60] * 400 + [250] * 500 + [900] * 300:
        t = R.choice(prose)
        i = R.randrange(max(1, len(t) - n))
        if re.search(r"[a-z]{3}", t[i:i + n]):
            add(t[i:i + n], 0, "x-1")
    return X, np.array(y), np.array([-1 if x == "x-1" else int(x[1:]) % 5 for x in g])


def matrix(texts):
    """One row per part of each message (the whole message is the first part)."""
    rows, own, first = [], [], []
    for i, t in enumerate(texts):
        for j, w in enumerate(w for w in windows(t) if w):
            rows.append({k: 1 + np.log(v) for k, v in features(w).items()})
            own.append(i); first.append(j == 0)
    dv = DictVectorizer(dtype=np.float32)
    M = dv.fit_transform(rows).tocsr()
    return dv.feature_names_, M, np.array(own), np.array(first)


def fit(M, own, first, y, use):
    """Honest messages teach with every part; attacks only as a whole, since some of their parts are innocent."""
    tr = use[own] & (first | (y[own] == 0))
    A = M[tr]
    df = np.asarray((A > 0).sum(0)).ravel()
    idf = (np.log((1 + A.shape[0]) / (1 + df)) + 1) * (df > 1)
    N = sp.csr_matrix(M.multiply(idf))
    n = np.sqrt(np.asarray(N.multiply(N).sum(1)).ravel()); n[n == 0] = 1
    N = sp.diags(1 / n) @ N
    lr = LogisticRegression(C=C, solver="liblinear", class_weight="balanced").fit(N[tr], y[own][tr])
    z = N @ lr.coef_[0]
    worst = np.full(len(y), -99.0); np.maximum.at(worst, own, z)
    return idf, lr.coef_[0], (1 - PART_WEIGHT) * z[first] + PART_WEIGHT * worst


def main():
    X, y, fold = corpus()
    names, M, own, first = matrix(X)
    z = np.zeros(len(X))
    for k in range(5):
        z[fold == k] = fit(M, own, first, y, fold != k)[2][fold == k]
    s = fold >= 0
    line = float(np.quantile(z[s & (y == 0)], 1 - MAX_FALSE_ALARM))
    print(f"{len(X)} training messages from {len(set(X))} distinct texts, {y.mean():.0%} attacks")
    print(f"cross-validated on ideas the model had not seen: AUC {roc_auc_score(y[s], z[s]):.3f}, "
          f"attacks caught {(z[s & (y == 1)] > line).mean():.1%} at {MAX_FALSE_ALARM:.0%} false alarms")
    idf, coef, full = fit(M, own, first, y, np.ones(len(X), bool))
    w = {k: [round(float(a), 2), round(float(b), 3)] for k, a, b in zip(names, idf, coef) if a > 0}
    bias = round(float(np.log(0.7 / 0.3)) - line, 4)      # the chosen line becomes a score of 0.70
    out = HERE.parents[1] / "pehredar" / "weights.json"
    out.write_text(json.dumps({"bias": bias, "weights": w}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    c = Classifier(w, bias)
    drift = max(abs(c.logit(X[i])[0] - full[i]) for i in range(0, len(X), 400))
    print(f"wrote {out.name}: {len(w)} features, {out.stat().st_size / 1e6:.1f} MB; plain-Python score matches (max gap {drift:.3f})")


if __name__ == "__main__":
    main()
