"""The two small models behind the entailment gate, run on CPU with ONNX Runtime.

Every model is pinned here and nowhere else: repository, commit, licence, and the sha256 of
each file we use. Weights live in a git-ignored cache (``DPDP_MODEL_DIR``, default
``.cache/models`` at the repository root). Loading never touches the network; only
``fetch()`` (``uv run python -m dpdp_lens.policy.models``) downloads, from the Hugging Face
hub, at the pinned commit, without any token, and checks every file's sha256.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

CACHE = Path(
    os.environ.get("DPDP_MODEL_DIR", Path(__file__).parents[2] / ".cache" / "models")
)


@dataclass(frozen=True)
class Pin:
    repo: str
    revision: str  # full commit hash: a branch could move under us
    licence: str
    files: dict[str, str]  # file in the repo -> sha256

    @property
    def name(self) -> str:
        return f"{self.repo}@{self.revision[:12]}"


EMBED = Pin(
    repo="BAAI/bge-small-en-v1.5",
    revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    licence="MIT",
    files={
        "onnx/model.onnx": "828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35",
        "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    },
)
NLI = Pin(
    repo="cross-encoder/nli-deberta-v3-xsmall",
    revision="a150876415327c80daeff35ca6f68f5ed8cf5c24",
    licence="Apache-2.0",
    files={
        "onnx/model.onnx": "7105da41f625c42eca24e9465ec99150d02a80e644659d7a1daa93a6357155d4",
        "tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
        "config.json": "8d9f07bf7ba54a6fc3b1962483056f94c39dcf188db4cf61843e1c88f94b2342",
    },
)
PINS = (EMBED, NLI)
# bge's instruction for the query side of a retrieval (from its model card); passages get none.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 512
BATCH = 32


def _path(pin: Pin, filename: str, download: bool = False) -> Path:
    from huggingface_hub import hf_hub_download

    return Path(
        hf_hub_download(
            pin.repo,
            filename,
            revision=pin.revision,
            cache_dir=CACHE,
            local_files_only=not download,
            token=False,
        )
    )


def available() -> bool:
    """True when every pinned file is in the cache (checked without the network)."""
    try:
        for pin in PINS:
            for f in pin.files:
                _path(pin, f)
    except OSError:  # huggingface_hub: LocalEntryNotFoundError, a FileNotFoundError
        return False
    return True


def fetch() -> None:
    """Download every pinned file into the cache and check its sha256."""
    for pin in PINS:
        for f, sha in pin.files.items():
            path = _path(pin, f, download=True)
            got = hashlib.sha256(path.read_bytes()).hexdigest()
            if got != sha:
                path.unlink()
                raise RuntimeError(f"{pin.repo}/{f}: sha256 {got}, pinned {sha}")
            print(f"ok {pin.name} {f}")


def _session(pin: Pin):
    import onnxruntime as ort

    return ort.InferenceSession(
        _path(pin, "onnx/model.onnx"), providers=["CPUExecutionProvider"]
    )


def _tokenizer(pin: Pin):
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(_path(pin, "tokenizer.json")))
    tok.enable_truncation(MAX_TOKENS)
    tok.enable_padding(pad_id=tok.token_to_id("[PAD]"), pad_token="[PAD]")
    return tok


def _run(session, encodings) -> np.ndarray:
    feed = {
        "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
        "attention_mask": np.array(
            [e.attention_mask for e in encodings], dtype=np.int64
        ),
        "token_type_ids": np.array([e.type_ids for e in encodings], dtype=np.int64),
    }
    wanted = {i.name for i in session.get_inputs()}
    return session.run(None, {k: v for k, v in feed.items() if k in wanted})[0]


class Embedder:
    """Sentence vectors from bge-small-en-v1.5: CLS token, unit length (cosine = dot)."""

    name = EMBED.name

    def __init__(self):
        self.session, self.tok = _session(EMBED), _tokenizer(EMBED)
        # ponytail: unbounded per-process cache; ~1.5 KB a sentence. Bound it if a worker
        # ever embeds millions of sentences.
        self.cache: dict[str, np.ndarray] = {}

    def __call__(self, texts: list[str], query: bool = False) -> np.ndarray:
        texts = [QUERY_PREFIX + t if query else t for t in texts]
        todo = [t for t in dict.fromkeys(texts) if t not in self.cache]
        for i in range(0, len(todo), BATCH):
            chunk = todo[i : i + BATCH]
            cls = _run(self.session, self.tok.encode_batch(chunk))[:, 0]
            cls /= np.linalg.norm(cls, axis=1, keepdims=True)
            self.cache.update(zip(chunk, cls))
        return np.array([self.cache[t] for t in texts]).reshape(len(texts), -1)


class Nli:
    """P(entailment) of (premise, hypothesis) pairs from nli-deberta-v3-xsmall."""

    name = NLI.name

    def __init__(self):
        self.session, self.tok = _session(NLI), _tokenizer(NLI)
        labels = json.loads(_path(NLI, "config.json").read_text())["id2label"]
        self.entail = next(int(i) for i, lab in labels.items() if lab == "entailment")

    def __call__(self, pairs: list[tuple[str, str]]) -> list[float]:
        out = []
        for i in range(0, len(pairs), BATCH):
            logits = _run(self.session, self.tok.encode_batch(pairs[i : i + BATCH]))
            p = np.exp(logits - logits.max(axis=1, keepdims=True))
            out += (p[:, self.entail] / p.sum(axis=1)).tolist()
        return out


if __name__ == "__main__":
    fetch()
