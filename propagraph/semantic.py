"""Optional multilingual sentence embeddings (AI matching).

Uses paraphrase-multilingual-MiniLM-L12-v2 through fastembed (ONNX, no PyTorch): 384 dimensions,
50+ languages, so an Indonesian rewording lands next to the English original.
Install with:  pip install -r requirements-ai.txt   (first use downloads about 240 MB).

The committed propagraph.rl already holds these vectors for every post, so judges can query them
without the model; the model is only needed to embed NEW text (Claim Check, live mode).
"""
import os

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SEM_DIM = 384
_model = None


def available() -> bool:
    if os.environ.get("PROPAGRAPH_NO_AI") == "1":
        return False
    try:
        import fastembed  # noqa: F401
        return True
    except ImportError:
        return False


def _load():
    global _model
    if _model is None:
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        from fastembed import TextEmbedding
        cache = os.environ.get("FASTEMBED_CACHE_PATH")
        _model = TextEmbedding(MODEL, cache_dir=os.path.expanduser(cache) if cache else None)
    return _model


def embed_many(texts: list[str]) -> list[list[float]]:
    import numpy as np
    vecs = np.array(list(_load().embed(texts)), dtype="float32")
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
    return [[round(float(x), 5) for x in v] for v in vecs]


def embed_one(text: str) -> list[float]:
    return embed_many([text])[0]
