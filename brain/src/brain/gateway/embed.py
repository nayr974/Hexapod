"""The embed path: an in-process embedder, not an engine call.

`docs/contracts/model-gateway.md`, "The embed path" (added by task 11 Part C).
Recall needs a 384-float vector per turn and per query, on the voice path,
inside a 0.4 s budget shared with two SQLite reads. bge-small is 12 layers and
133 MB of fp32 weights; on this box a short query takes ~3 ms on two CPU
threads. Sending that to Tier A or Tier B would cost an HTTP round trip, a
queue slot on an engine whose whole job is the spoken turn, and a second model
to keep resident. So the embedder runs in this process, behind the same
gateway object and the same ledger, and `tier` on its ledger row is the string
`"embed"` -- a value the two engine tiers can never take.

What is here:

* `Embedder`, the protocol: `dim`, `encode(texts, *, query=False)`, and an
  optional `count_tokens`. Anything that satisfies it is pluggable, which is
  what makes the deadline and the ledger testable without the weights.
* `BgeSmallEmbedder`, the real one: onnxruntime on the CPU provider over
  `BAAI/bge-small-en-v1.5`'s own `onnx/model.onnx`, `tokenizers` for the
  WordPiece, CLS pooling and an L2 normalise. No torch, no
  sentence-transformers, no optimum: `deploy/models.md` keeps one runtime per
  model and this one is 133 MB of ONNX plus a 700 KB tokenizer.
* `HashEmbedder`, a deterministic vector from the text's own bytes. Not a
  semantic model and never presented as one; it is what the tests use and what
  a box with no snapshot degrades to, so recall returns an empty block rather
  than raising (`docs/rules/brain-core.md` section 11, "Recall is garnish").

Pooling is CLS, then L2: `1_Pooling/config.json` in the pinned snapshot says
`pooling_mode_cls_token: true` and every other mode false, and the model card's
usage normalises. Queries get bge's retrieval instruction prefix; stored text
does not. That asymmetry is the model's, not ours.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import struct
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

log = logging.getLogger(__name__)

#: bge-small-en-v1.5. Must equal `brain.store.EMBEDDING_DIM`; the gateway does
#: not import the store (see `ledger.py`), so the two are checked by the
#: contract test rather than by an import.
EMBED_DIM = 384

#: Pinned in `bench/11/partC/MODELS-NOTE.md` with the file hashes.
MODEL_REPO = "BAAI/bge-small-en-v1.5"
MODEL_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

#: The model card's retrieval instruction: applied to the *query* only.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

#: `config.json`: `max_position_embeddings: 512`. Longer text is truncated, not
#: chunked -- a recalled turn that needs more than 512 WordPiece tokens is not a
#: turn, and chunking is a corpus decision this slice does not make.
MAX_TOKENS = 512

#: Two of the twenty cores. The embedder shares this box with two vLLM engines,
#: a TTS container and an STT server; a thread pool sized to the machine would
#: win milliseconds here and cost them elsewhere. Measured in
#: `bench/11/partC/recall-timing.txt`.
DEFAULT_THREADS = 2


@runtime_checkable
class Embedder(Protocol):
    """What `ModelGateway.embed` needs. Implement it and it plugs in."""

    @property
    def dim(self) -> int: ...

    def encode(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]: ...


def snapshot_dir(
    repo: str = MODEL_REPO, revision: str = MODEL_REVISION, *, hf_home: str | None = None
) -> Path:
    """Where the pinned snapshot lives in the HF cache. May not exist."""
    root = Path(hf_home or os.environ.get("HF_HOME") or (Path.home() / ".cache" / "huggingface"))
    return root / "hub" / ("models--" + repo.replace("/", "--")) / "snapshots" / revision


class BgeSmallEmbedder:
    """bge-small-en-v1.5 on onnxruntime's CPU provider. Loads on first use.

    Construction is cheap and never touches the disk; `load()` is where the
    167 ms goes, and the brain calls it at startup so no turn pays for it.
    """

    def __init__(
        self,
        model_dir: str | os.PathLike[str] | None = None,
        *,
        threads: int = DEFAULT_THREADS,
        max_tokens: int = MAX_TOKENS,
        query_prefix: str = QUERY_PREFIX,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else snapshot_dir()
        self.threads = threads
        self.max_tokens = max_tokens
        self.query_prefix = query_prefix
        self.load_s: float | None = None
        self._lock = threading.Lock()
        self._session: Any = None
        self._tokenizer: Any = None
        self._inputs: tuple[str, ...] = ()
        self._tokens = 0

    @property
    def dim(self) -> int:
        return EMBED_DIM

    @property
    def onnx_path(self) -> Path:
        return self.model_dir / "onnx" / "model.onnx"

    @property
    def tokenizer_path(self) -> Path:
        return self.model_dir / "tokenizer.json"

    def available(self) -> bool:
        """True when the pinned snapshot is on this box."""
        return self.onnx_path.is_file() and self.tokenizer_path.is_file()

    def load(self) -> float:
        """Build the session and the tokenizer; return the seconds it took.

        Idempotent, and safe to call from more than one thread: the second
        caller waits and gets the first load's number.
        """
        with self._lock:
            if self._session is not None:
                return self.load_s or 0.0
            import numpy as np  # noqa: F401 - imported here so the module is importable without it

            from brain.ort_quiet import load_onnxruntime

            ort = load_onnxruntime()  # 857: its telemetry off, set before the import
            from tokenizers import Tokenizer

            if not self.available():
                raise FileNotFoundError(
                    f"no bge-small snapshot at {self.model_dir}: fetch it with "
                    "`uv run python bench/11/partC/fetch_bge_small.py` "
                    f"({MODEL_REPO} @ {MODEL_REVISION})"
                )
            t0 = time.perf_counter()
            options = ort.SessionOptions()
            options.intra_op_num_threads = self.threads
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(
                str(self.onnx_path), options, providers=["CPUExecutionProvider"]
            )
            tokenizer = Tokenizer.from_file(str(self.tokenizer_path))
            tokenizer.enable_truncation(max_length=self.max_tokens)
            self._session = session
            self._tokenizer = tokenizer
            self._inputs = tuple(i.name for i in session.get_inputs())
            self.load_s = time.perf_counter() - t0
            log.info(
                "embedder: %s @ %s loaded in %.3f s (%d threads, CPU provider)",
                MODEL_REPO,
                MODEL_REVISION[:8],
                self.load_s,
                self.threads,
            )
            return self.load_s

    def count_tokens(self) -> int:
        """WordPiece tokens the last `encode` fed the model. Ledger accounting."""
        return self._tokens

    def encode(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        """One unit-length 384-float vector per text, in order.

        Blocking and CPU-bound; `ModelGateway.embed` runs it off the event loop.
        """
        items = list(texts)
        if not items:
            self._tokens = 0
            return []
        if self._session is None:
            self.load()
        import numpy as np

        prepared = [(self.query_prefix + t) if query else t for t in items]
        encodings = self._tokenizer.encode_batch(prepared)
        width = max(len(e.ids) for e in encodings)
        ids = np.zeros((len(encodings), width), dtype=np.int64)
        mask = np.zeros((len(encodings), width), dtype=np.int64)
        types = np.zeros((len(encodings), width), dtype=np.int64)
        for row, enc in enumerate(encodings):
            n = len(enc.ids)
            ids[row, :n] = enc.ids
            mask[row, :n] = enc.attention_mask
            types[row, :n] = enc.type_ids
        self._tokens = int(mask.sum())
        feeds: dict[str, Any] = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._inputs:
            feeds["token_type_ids"] = types
        hidden = self._session.run(None, feeds)[0]
        # CLS pooling (`1_Pooling/config.json`), then L2 -- so a cosine distance
        # from sqlite-vec is 1 - the dot product, and the store's
        # `distance_metric=cosine` and this normalise agree.
        cls = hidden[:, 0, :]
        norms = np.linalg.norm(cls, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        return (cls / norms).astype("float64").tolist()


class HashEmbedder:
    """A deterministic vector from the text's bytes. Not a semantic model.

    It exists so the deadline, the ledger row, the store round trip and the
    recall block can be tested without 133 MB of weights, and so a box whose
    snapshot is missing degrades to an empty recall block instead of an
    exception on the voice path. Word-level hashing means an exact repeated
    word still lifts the cosine, which is enough to make a merge test mean
    something; it is not enough to call it retrieval.
    """

    def __init__(self, dim: int = EMBED_DIM) -> None:
        self._dim = dim
        self._tokens = 0

    @property
    def dim(self) -> int:
        return self._dim

    def count_tokens(self) -> int:
        return self._tokens

    def encode(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        out: list[list[float]] = []
        tokens = 0
        for text in texts:
            vector = [0.0] * self._dim
            words = (text or "").lower().split()
            tokens += len(words)
            for word in words or [""]:
                digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
                index = struct.unpack("<Q", digest)[0] % self._dim
                sign = 1.0 if digest[0] & 1 else -1.0
                vector[index] += sign
            norm = math.sqrt(sum(v * v for v in vector)) or 1.0
            out.append([v / norm for v in vector])
        self._tokens = tokens
        return out


def default_embedder() -> Embedder:
    """The real embedder when the pinned snapshot is here, the hash one when not."""
    real = BgeSmallEmbedder()
    if real.available():
        return real
    log.warning(
        "embedder: no %s snapshot at %s; falling back to HashEmbedder (recall will be weak)",
        MODEL_REPO,
        real.model_dir,
    )
    return HashEmbedder()


__all__ = [
    "DEFAULT_THREADS",
    "EMBED_DIM",
    "MAX_TOKENS",
    "MODEL_REPO",
    "MODEL_REVISION",
    "QUERY_PREFIX",
    "BgeSmallEmbedder",
    "Embedder",
    "HashEmbedder",
    "default_embedder",
    "snapshot_dir",
]
