"""Tiny deterministic text embedder: hashed word unigrams + bigrams.

No model download, so judges can run Propagraph offline in seconds. The same
algorithm is implemented in web/app.js so the browser produces identical vectors.
Reworded propaganda keeps most of its key words, which is enough for variant matching
on the demo data. Swap in a sentence-embedding model for real-world use.
"""
import math
import re

DIM = 256
_STOP = set(
    "a an the and or of to in on for is are was were be been it its this that with as at by "
    "from they them their we our you your he she his her not no but so if into about will "
    "would can could has have had do does did just very than then there here what who why how".split()
)


def fnv1a(text: str) -> int:
    h = 0x811C9DC5
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    words = [w for w in words if w not in _STOP and len(w) > 2]
    # crude stemming so "plots"/"plot", "poisoning"/"poison" collide
    out = []
    for w in words:
        for suf in ("ing", "ed", "es", "s"):
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


def embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    toks = tokens(text)
    feats = toks + [a + "_" + b for a, b in zip(toks, toks[1:])]
    for f in feats:
        h = fnv1a(f)
        sign = 1.0 if (h >> 31) & 1 == 0 else -1.0
        vec[h % DIM] += sign * (1.0 if "_" not in f else 0.5)
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]
