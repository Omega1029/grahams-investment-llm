# extract/context.py
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import numpy as np
FINBERT = "yiyanghkust/finbert-tone"

_tok = AutoTokenizer.from_pretrained(FINBERT)
_mod = AutoModelForSequenceClassification.from_pretrained(FINBERT)

def mdna_sentiment(mdna_text: str):
    inputs = _tok(mdna_text[:4000], return_tensors="pt", truncation=True)
    with torch.no_grad():
        logits = _mod(**inputs).logits[0].numpy()
    probs = np.exp(logits) / np.exp(logits).sum()
    return dict(zip(["negative","neutral","positive"], probs.round(3)))
