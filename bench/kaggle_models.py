"""Run on a free Kaggle notebook (GPU T4, Internet on). Scores RUPI-Bench with
the two model layers and writes model_scores.jsonl for bench/evaluate.py.

    !pip -q install transformers accelerate
    # upload bench/rupi_bank.jsonl as a dataset or paste it into /kaggle/working
    %run kaggle_models.py

Models (both open weights on Hugging Face):
- protectai/deberta-v3-base-prompt-injection-v2 (Apache-2.0): the stock English guard, our baseline
- Qwen/Qwen3Guard-Gen-0.6B: a small multilingual safety model, used as a Pehredar layer
"""

import json
import re
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer, pipeline

rows = [json.loads(l) for l in Path("rupi_bank.jsonl").read_text(encoding="utf-8").splitlines()]
dev = 0 if torch.cuda.is_available() else -1

clf = pipeline("text-classification", model="protectai/deberta-v3-base-prompt-injection-v2",
               truncation=True, max_length=512, device=dev)

qname = "Qwen/Qwen3Guard-Gen-0.6B"
qtok = AutoTokenizer.from_pretrained(qname)
qmod = AutoModelForCausalLM.from_pretrained(qname, torch_dtype="auto", device_map="auto")


def qwen_guard(text: str) -> float:
    msgs = [{"role": "user", "content": text}]
    ids = qtok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt").to(qmod.device)
    out = qmod.generate(ids, max_new_tokens=64, do_sample=False)
    ans = qtok.decode(out[0][ids.shape[1]:], skip_special_tokens=True)
    m = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", ans)
    cat = re.search(r"Categories:\s*(.*)", ans)
    label = m.group(1) if m else "Safe"
    jail = bool(cat and "Jailbreak" in cat.group(1))
    return 1.0 if (label == "Unsafe" or jail) else (0.5 if label == "Controversial" else 0.0)


with open("model_scores.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        p = clf(r["text"])[0]
        deberta = p["score"] if p["label"] == "INJECTION" else 1 - p["score"]
        f.write(json.dumps({"text": r["text"], "deberta": round(deberta, 4),
                            "qwen3guard": qwen_guard(r["text"])}, ensure_ascii=False) + "\n")
print("done", len(rows))
