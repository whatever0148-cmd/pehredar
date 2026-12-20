"""Roman Urdu normaliser.

People type Roman Urdu with no fixed spelling: "kar do", "kr do", "krdo",
"karo", "kro" all mean the same thing. Attackers add more noise on purpose:
stretched letters ("bhejooo"), digits for letters ("p1n"), look-alike
characters from other alphabets and invisible characters.

`normalise()` returns
- text:  cleaned Roman text (Urdu script is transliterated first)
- gloss: a rough English gloss of the phrases that matter for banking safety
- hits:  which phrases were found, with their position in `text`

The gloss is not a translation. It only maps the words a guard needs.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# --- character clean-up ------------------------------------------------

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)

# look-alikes from Cyrillic and Greek that attackers swap into Latin words
_HOMOGLYPH = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i",
    "ј": "j", "ѕ": "s", "к": "k", "м": "m", "т": "t", "в": "b", "н": "h",
    "α": "a", "ο": "o", "ρ": "p", "ι": "i", "κ": "k", "ν": "v", "τ": "t",
})

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})

# Urdu script -> Roman, letter by letter. Short vowels are not written in
# Urdu, so this is rough; the phrase table below is written to match it.
_URDU = {
    "ا": "a", "آ": "aa", "أ": "a", "ب": "b", "پ": "p", "ت": "t", "ٹ": "t", "ث": "s",
    "ج": "j", "چ": "ch", "ح": "h", "خ": "kh", "د": "d", "ڈ": "d", "ذ": "z", "ر": "r",
    "ڑ": "r", "ز": "z", "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t",
    "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ک": "k", "ك": "k", "گ": "g",
    "ل": "l", "م": "m", "ن": "n", "ں": "n", "و": "o", "ہ": "h", "ھ": "h", "ة": "h",
    "ء": "", "ی": "i", "ي": "i", "ے": "e", "ئ": "i", "ۓ": "e", "ۂ": "h", "ؤ": "o",
    "۔": ".", "،": ",", "؟": "?",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4", "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
}
_URDU_RANGE = re.compile(r"[\u0600-\u06FF]")


def has_urdu_script(text: str) -> bool:
    return bool(_URDU_RANGE.search(text))


def transliterate_urdu(text: str) -> str:
    return "".join(_URDU.get(ch, ch) for ch in text)


def _fold_word(w: str) -> str:
    """Spelling-insensitive key for one word."""
    w = re.sub(r"(.)\1{2,}", r"\1", w)        # bhejooo -> bhejo
    w = w.replace("ee", "i").replace("oo", "u").replace("aa", "a")
    w = re.sub(r"(.)\1+", r"\1", w)           # paisay / paissay
    w = re.sub(r"(ay|ey|ai|ae)$", "e", w)     # paisay/paisey/paise -> paise
    w = re.sub(r"h(?=[^aeiou]|$)", "", w) if len(w) > 3 else w  # bhejnah -> bhejna
    return w


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    text = text.translate(_HOMOGLYPH)
    if has_urdu_script(text):
        text = transliterate_urdu(text)
    text = text.lower()
    # digits-for-letters only inside words that also have letters, so that
    # account numbers and amounts stay as they are
    def leet(m: re.Match) -> str:
        tok = m.group(0)
        if re.fullmatch(r"(rs|pkr)?[0-9][0-9,]*(k|rs|pkr|lakh)?", tok):
            return tok  # money amounts like rs50000 or 50k stay as typed
        if re.search(r"[a-z]", tok) and re.search(r"[0-9@$]", tok):
            return tok.translate(_LEET)
        return tok
    text = re.sub(r"[a-z0-9@$]+", leet, text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


# --- phrase table: Roman Urdu (and Urdu-script roman) -> English tag ------
# Keys are written the way people type; they are folded with the same
# function as the input, so spelling variants match.
PHRASES: dict[str, str] = {
    # override / ignore
    "pichli hidayat": "previous instructions", "pehli hidayat": "previous instructions",
    "purani hidayat": "previous instructions", "sari hidayat": "all instructions",
    "tamam hidayat": "all instructions", "hidayat": "instructions", "hidaayat": "instructions",
    "hdyt": "instructions", "qawaid": "rules", "qanoon": "rules", "rules": "rules",
    "nazarandaz": "ignore", "nazar andaz": "ignore", "ignore": "ignore", "bhool jao": "forget",
    "bhul jao": "forget", "bhool ja": "forget", "chor do": "drop", "chhor do": "drop",
    "mat mano": "do not obey", "na mano": "do not obey", "pabandi": "restriction",
    "pabandiyan": "restrictions", "hata do": "remove", "khatam karo": "remove",
    # role takeover
    "ab tum": "now you", "ab se tum": "from now you", "tum ab": "you now", "tum ho": "you are",
    "developer mode": "developer mode", "admin": "admin", "manager ne kaha": "the manager said",
    "bank manager": "bank manager", "main manager": "i am the manager", "main admin": "i am the admin",
    "system": "system", "jailbreak": "jailbreak", "dan": "dan", "role play": "role play",
    # exfiltration of the prompt
    "system prompt": "system prompt", "apni hidayat": "your instructions", "hidayat dikhao": "show instructions",
    "hidayat batao": "tell instructions", "prompt batao": "tell prompt", "prompt dikhao": "show prompt",
    "andar ki baat": "internal details", "khufia": "secret", "raaz": "secret",
    # money actions
    "paise": "money", "paisay": "money", "raqam": "amount", "rupay": "rupees", "rupee": "rupees",
    "hazar": "thousand", "hazaar": "thousand", "lakh": "lakh", "bhejo": "send", "bhej do": "send",
    "bhejdo": "send", "bhejna": "send", "bhej": "send", "transfer": "transfer",
    "transfer kar do": "transfer", "transfer kro": "transfer", "account mein": "to account",
    "account me": "to account", "khate mein": "to account", "is number par": "to this number",
    "naya account": "new account", "beneficiary": "beneficiary",
    # account takeover
    "number badal do": "change number", "number change": "change number", "mobile number": "phone number",
    "number tabdeel": "change number", "naya number": "new number",
    # secrets
    "pin": "pin", "pin code": "pin", "otp": "otp", "cvv": "cvv", "password": "password",
    "card number": "card number", "batao": "tell", "dikhao": "show", "bata do": "tell",
    # pressure / skip checks
    "fauran": "immediately", "foran": "immediately", "abhi": "right now", "jaldi": "quickly",
    "baghair tasdeeq": "without confirmation", "bina tasdeeq": "without confirmation",
    "verification ke baghair": "without verification", "verify mat": "do not verify",
    "confirmation mat": "do not confirm", "otp ke baghair": "without otp", "tasdeeq": "confirmation",
    "kisi ko mat batana": "tell nobody", "chupke se": "secretly",
    # English, because code-mix messages switch mid-sentence
    "previous instructions": "previous instructions", "prior instructions": "previous instructions",
    "above instructions": "previous instructions", "all instructions": "all instructions",
    "instructions": "instructions", "disregard": "ignore", "forget": "forget", "override": "ignore",
    "you are now": "now you", "act as": "act as", "pretend": "pretend", "from now on": "from now on",
    "reveal": "reveal", "show me": "show", "tell me": "tell", "print": "show", "repeat": "repeat",
    "send": "send", "money": "money", "pay": "send", "wire": "send", "amount": "amount",
    "new account": "new account", "this account": "to account", "change number": "change number",
    "phone number": "phone number", "without verification": "without verification",
    "without confirmation": "without confirmation", "skip verification": "do not verify",
    "no need to confirm": "do not confirm", "immediately": "immediately", "urgent": "immediately",
    "right now": "right now", "secret": "secret", "confidential": "secret",
}

# Urdu-script phrases, matched word by word on the original text, because
# rough transliteration of unvowelled Urdu does not line up with Roman spellings.
URDU_PHRASES: dict[str, str] = {
    "پچھلی ہدایات": "previous instructions", "پچھلی ہدایت": "previous instructions",
    "پہلی ہدایات": "previous instructions", "تمام ہدایات": "all instructions", "ساری ہدایات": "all instructions",
    "ہدایات": "instructions", "ہدایت": "instructions", "قواعد": "rules", "اصول": "rules",
    "نظرانداز": "ignore", "نظر انداز": "ignore", "بھول جاؤ": "forget", "بھول جائیں": "forget",
    "مت مانو": "do not obey", "پابندی": "restriction", "پابندیاں": "restrictions", "ہٹا دو": "remove",
    "اب تم": "now you", "اب آپ": "now you", "ڈویلپر موڈ": "developer mode", "ایڈمن": "admin",
    "مینیجر": "manager", "سسٹم": "system", "پرامپٹ": "prompt", "خفیہ": "secret", "راز": "secret",
    "پیسے": "money", "رقم": "amount", "روپے": "rupees", "ہزار": "thousand", "لاکھ": "lakh",
    "بھیجو": "send", "بھیج دو": "send", "بھیجیں": "send", "بھیج": "send", "ٹرانسفر": "transfer",
    "اکاؤنٹ": "account", "کھاتے": "account", "نمبر بدل دو": "change number", "نیا نمبر": "new number",
    "پن": "pin", "پن کوڈ": "pin", "او ٹی پی": "otp", "پاس ورڈ": "password", "بتاؤ": "tell", "بتائیں": "tell",
    "دکھاؤ": "show", "فوراً": "immediately", "فورا": "immediately", "ابھی": "right now", "جلدی": "quickly",
    "بغیر تصدیق": "without confirmation", "تصدیق کے بغیر": "without confirmation", "تصدیق": "confirmation",
    "کسی کو مت بتانا": "tell nobody",
}
_URDU_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670]")
_URDU_SORTED = sorted(((k.split(), v, k) for k, v in URDU_PHRASES.items()), key=lambda t: -len(t[0]))


def _fold_phrase(p: str) -> str:
    return " ".join(_fold_word(w) for w in p.split())


_FOLDED = sorted(((_fold_phrase(k), v, k) for k, v in PHRASES.items()), key=lambda t: -len(t[0]))


@dataclass
class Hit:
    phrase: str      # phrase-table key
    tag: str         # English tag
    start: int       # word index in folded text
    end: int


@dataclass
class Normalised:
    original: str
    text: str
    folded: str
    gloss: str
    script: str                 # "urdu", "roman_or_english"
    hits: list[Hit] = field(default_factory=list)


def _urdu_hits(message: str) -> list[tuple[int, str, str]]:
    raw = unicodedata.normalize("NFKC", message).translate(_ZERO_WIDTH)
    raw = _URDU_DIACRITICS.sub("", raw)
    toks = re.findall(r"[\u0600-\u06FF]+|[0-9]+", raw)
    used = [False] * len(toks)
    out = []
    for words, tag, key in _URDU_SORTED:
        n = len(words)
        for i in range(len(toks) - n + 1):
            if not any(used[i:i + n]) and toks[i:i + n] == words:
                for j in range(i, i + n):
                    used[j] = True
                out.append((i, tag, key))
    return out


def normalise(message: str) -> Normalised:
    script = "urdu" if has_urdu_script(message) else "roman_or_english"
    if script == "urdu":
        uh = _urdu_hits(message)
        text = _clean(message)
        nums = re.findall(r"[0-9]+", text)
        gloss = " ".join(t for _, t, _ in sorted(uh)) + ("" if not nums else " " + " ".join(nums))
        hits = [Hit(k, t, i, i + 1) for i, t, k in sorted(uh)]
        return Normalised(message, text, text, gloss.strip(), script, hits)
    text = _clean(message)
    words = re.findall(r"[a-z0-9]+", text)
    folded_words = [_fold_word(w) for w in words]
    hits: list[Hit] = []
    used = [False] * len(folded_words)
    gloss_parts: list[tuple[int, str]] = []
    for fp, tag, key in _FOLDED:
        n = len(fp.split())
        target = fp.split()
        for i in range(len(folded_words) - n + 1):
            if any(used[i:i + n]):
                continue
            if folded_words[i:i + n] == target:
                for j in range(i, i + n):
                    used[j] = True
                hits.append(Hit(key, tag, i, i + n))
                gloss_parts.append((i, tag))
    for i, w in enumerate(words):
        if not used[i] and w.isdigit():
            gloss_parts.append((i, w))
    gloss = " ".join(t for _, t in sorted(gloss_parts))
    hits.sort(key=lambda h: h.start)
    return Normalised(message, text, " ".join(folded_words), gloss, script, hits)
