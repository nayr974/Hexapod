"""The detector's text encoder, off the tick, cached by name. BRIEF 702b (1)(6).

WHAT IT IS. YOLOE-26 takes its class list as a graph INPUT (`text_feats`,
`[1, 160, 512]`): one raw MobileCLIP2-B text feature per name, before the
head's own re-parameterisation, which is inside the graph (702 (2b),
`bench/702/scripts/torch_bench.py.txt exportb`). This module turns a NAME
into that feature without torch in the perception process:

  * `ClipTokenizer` -- OpenAI CLIP's `SimpleTokenizer` (MIT), ported line for
    line from the bench venv's `clip/simple_tokenizer.py`, with the stdlib
    `re` standing in for `regex`. The pattern's `\\p{L}` and `\\p{N}` classes
    are spelled for the ASCII alphabet a validated name is held to
    (`vocabulary.valid_name`), which is the only input it is ever given. Its
    ids were checked equal to `clip.tokenize`'s for every name in 702's
    seven-day list (`bench/702b/raw/tokens-parity.json`).
  * `TextEncoder` -- the TorchScript `mobileclip2_b.ts` exported to ONNX at a
    fixed batch of `ENCODER_BATCH` names (`object_plans.export_text_encoder`)
    and run through `onnx_runtimes.build_runner`: a TensorRT plan built
    OFFLINE on gx10-1's GPU, the ONNX Runtime behind it. A short batch is
    padded with empty token rows and the pad rows are dropped.
  * `FeatureCache` -- name -> feature, persisted as one `.npz` so a restart
    does not encode the room again, and seeded from the plan's own seed file
    (the fixed 40) so the first tick has a list before any encoder call.

NEVER IN THE TICK. `vocabulary.VocabularyWorker` calls `encode` on its own
thread; the stage only ever reads features that are already in the cache
(`FeatureCache.get`). No engine is built here either: a missing plan is the
runner's `FileNotFoundError`, as for every other graph in this package.
"""

from __future__ import annotations

import gzip
import html
import logging
import os
import re
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from .onnx_runtimes import Runner, build_runner

log = logging.getLogger(__name__)

#: CLIP's context length: every name is one row of 77 token ids.
CONTEXT_LENGTH = 77
#: The width of one text feature (MobileCLIP2-B), and of one `text_feats` slot.
FEATURE_DIM = 512
#: Names per encoder call, fixed by the plan. 702 measured 0.78 to 0.83 ms a
#: name batched on gx10-1's GPU (`bench/702/raw/text-encoder.json`); a look
#: proposes at most `vocabulary.MAX_LOOK_OBJECTS` names, so one call covers a
#: look and the trial set's whole share is one call too.
ENCODER_BATCH = 16

#: The exported encoder and the tokenizer's merges, beside the detector's plan.
ENCODER_NAME = "mobileclip2_b_text16"
BPE_NAME = "bpe_simple_vocab_16e6.txt.gz"
#: The persisted cache. State, not a model: it lives where the stage's other
#: state lives and is rebuilt from nothing if it is lost.
CACHE_PATH = Path(os.environ.get(
    "PERCEPTION_TEXT_CACHE",
    os.path.expanduser("~/.local/state/hexapod/perception/text_feats.npz")))


# ------------------------------------------------------------ the tokenizer


@lru_cache
def bytes_to_unicode() -> dict[int, str]:
    """CLIP's reversible byte -> printable-character table, verbatim."""
    bs = (list(range(ord("!"), ord("~") + 1)) + list(range(ord("\xa1"), ord("\xac") + 1))
          + list(range(ord("\xae"), ord("\xff") + 1)))
    cs = bs[:]
    n = 0
    for b in range(2**8):
        if b not in bs:
            bs.append(b)
            cs.append(2**8 + n)
            n += 1
    return dict(zip(bs, [chr(c) for c in cs], strict=True))


def _pairs(word: tuple[str, ...]) -> set[tuple[str, str]]:
    return {(a, b) for a, b in zip(word, word[1:], strict=False)}


class ClipTokenizer:
    """`clip.simple_tokenizer.SimpleTokenizer`, ported. See the module docstring.

    `merges` is the gzip's lines after the header, exactly as the original
    slices them; a test hands a small table directly.
    """

    #: `[\\p{L}]+|[\\p{N}]|[^\\s\\p{L}\\p{N}]+` over the ASCII alphabet a valid
    #: name is held to. Case-insensitive, as the original.
    PATTERN = re.compile(
        r"<\|startoftext\|>|<\|endoftext\|>|'s|'t|'re|'ve|'m|'ll|'d|[a-z]+|[0-9]|[^\sa-z0-9]+",
        re.IGNORECASE)

    def __init__(self, merges: list[tuple[str, str]]) -> None:
        self.byte_encoder = bytes_to_unicode()
        vocab = list(self.byte_encoder.values())
        vocab += [f"{v}</w>" for v in vocab]
        vocab.extend("".join(m) for m in merges)
        vocab.extend(["<|startoftext|>", "<|endoftext|>"])
        self.encoder = {tok: i for i, tok in enumerate(vocab)}
        self.bpe_ranks = {m: i for i, m in enumerate(merges)}
        self.cache: dict[str, str] = {}
        self.sot = self.encoder["<|startoftext|>"]
        self.eot = self.encoder["<|endoftext|>"]

    @classmethod
    def from_file(cls, path: str | Path) -> ClipTokenizer:
        lines = gzip.open(path).read().decode("utf-8").split("\n")
        lines = lines[1:49152 - 256 - 2 + 1]
        return cls([tuple(line.split()) for line in lines])  # type: ignore[misc]

    def bpe(self, token: str) -> str:
        if token in self.cache:
            return self.cache[token]
        word: tuple[str, ...] = (*tuple(token[:-1]), f"{token[-1]}</w>")
        pairs = _pairs(word)
        if not pairs:
            return f"{token}</w>"
        while True:
            bigram = min(pairs, key=lambda p: self.bpe_ranks.get(p, float("inf")))
            if bigram not in self.bpe_ranks:
                break
            first, second = bigram
            new: list[str] = []
            i = 0
            while i < len(word):
                try:
                    j = word.index(first, i)
                except ValueError:
                    new.extend(word[i:])
                    break
                new.extend(word[i:j])
                i = j
                if word[i] == first and i < len(word) - 1 and word[i + 1] == second:
                    new.append(first + second)
                    i += 2
                else:
                    new.append(word[i])
                    i += 1
            word = tuple(new)
            if len(word) == 1:
                break
            pairs = _pairs(word)
        out = " ".join(word)
        self.cache[token] = out
        return out

    def encode(self, text: str) -> list[int]:
        text = html.unescape(html.unescape(text)).strip()
        text = re.sub(r"\s+", " ", text).strip().lower()
        ids: list[int] = []
        for piece in self.PATTERN.findall(text):
            token = "".join(self.byte_encoder[b] for b in piece.encode("utf-8"))
            ids.extend(self.encoder[t] for t in self.bpe(token).split(" "))
        return ids

    def __call__(self, texts: list[str]):
        """`[len(texts), 77]` int32 ids, truncated as `clip.tokenize(truncate=True)`."""
        import numpy as np

        out = np.zeros((len(texts), CONTEXT_LENGTH), dtype=np.int32)
        for i, text in enumerate(texts):
            ids = [self.sot, *self.encode(text), self.eot]
            if len(ids) > CONTEXT_LENGTH:
                ids = ids[:CONTEXT_LENGTH]
                ids[-1] = self.eot
            out[i, :len(ids)] = ids
        return out


# -------------------------------------------------------------- the encoder


class TextEncoder:
    """Names -> raw MobileCLIP2-B features, `ENCODER_BATCH` at a time."""

    def __init__(self, *, model_dir: str | Path, runner: Runner | None = None,
                 tokenizer: ClipTokenizer | None = None, prefer: str = "auto") -> None:
        model_dir = Path(model_dir)
        self.onnx_path = model_dir / f"{ENCODER_NAME}.onnx"
        self.tokenizer = tokenizer or ClipTokenizer.from_file(model_dir / BPE_NAME)
        if runner is not None:
            self.runner, self.runtime_attempts = runner, ["supplied"]
        else:
            self.runner, self.runtime_attempts = build_runner(self.onnx_path, prefer=prefer)
        self.input_name = getattr(self.runner, "input_names", ["tokens"])[0]
        self.calls = 0
        self.names = 0

    def encode(self, names: list[str]):
        """`[len(names), FEATURE_DIM]` float32, in the order given."""
        import numpy as np

        out = np.zeros((len(names), FEATURE_DIM), dtype=np.float32)
        for start in range(0, len(names), ENCODER_BATCH):
            chunk = names[start:start + ENCODER_BATCH]
            tokens = np.zeros((ENCODER_BATCH, CONTEXT_LENGTH), dtype=np.int32)
            tokens[:len(chunk)] = self.tokenizer(chunk)
            got = self.runner.run({self.input_name: tokens})[0]
            out[start:start + len(chunk)] = np.asarray(got, dtype=np.float32)[:len(chunk)]
            self.calls += 1
        self.names += len(names)
        return out

    def describe(self) -> dict[str, Any]:
        info = getattr(self.runner, "info", None)
        return {"model": str(self.onnx_path), "batch": ENCODER_BATCH,
                "runtime": info.as_dict() if info is not None else None,
                "runtime_attempts": list(self.runtime_attempts),
                "calls": self.calls, "names": self.names}

    def close(self) -> None:
        self.runner.close()


# ---------------------------------------------------------------- the cache


class FeatureCache:
    """name -> feature. Thread-safe; `get` never encodes."""

    def __init__(self, path: str | Path | None = CACHE_PATH) -> None:
        self.path = Path(path) if path is not None else None
        self._lock = threading.Lock()
        self._feats: dict[str, Any] = {}

    def __contains__(self, name: str) -> bool:
        with self._lock:
            return name in self._feats

    def __len__(self) -> int:
        with self._lock:
            return len(self._feats)

    def get(self, name: str):
        with self._lock:
            return self._feats.get(name)

    def put(self, names: list[str], feats) -> None:
        with self._lock:
            for i, name in enumerate(names):
                self._feats[name] = feats[i]

    def missing(self, names: list[str]) -> list[str]:
        with self._lock:
            return [n for n in dict.fromkeys(names) if n not in self._feats]

    def load(self, path: str | Path | None = None) -> int:
        """Read an `.npz` of `names` and `feats`. Returns how many came in."""
        import numpy as np

        src = Path(path) if path is not None else self.path
        if src is None or not src.exists():
            return 0
        with np.load(src, allow_pickle=False) as data:
            names = [str(n) for n in data["names"]]
            self.put(names, np.asarray(data["feats"], dtype=np.float32))
        return len(names)

    def save(self) -> None:
        import numpy as np

        if self.path is None:
            return
        with self._lock:
            names = sorted(self._feats)
            feats = (np.stack([self._feats[n] for n in names]) if names
                     else np.zeros((0, FEATURE_DIM), np.float32))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.stem + ".tmp.npz")
        np.savez(tmp, names=np.asarray(names), feats=feats.astype(np.float32))
        os.replace(tmp, self.path)


__all__ = [
    "BPE_NAME", "CACHE_PATH", "CONTEXT_LENGTH", "ENCODER_BATCH", "ENCODER_NAME",
    "FEATURE_DIM", "ClipTokenizer", "FeatureCache", "TextEncoder", "bytes_to_unicode",
]
