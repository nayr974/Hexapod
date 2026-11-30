"""Build the detector's graphs and plans, OFFLINE. BRIEF 702b (1)(6).

NEVER IMPORTED BY THE TICK. This is the deploy step that makes the files
`detect_objects` and `text_encoder` load: run once on gx10-1 in a bench venv
that has torch and ultralytics (702's: ultralytics 8.4.223, torch
2.14.0+cu130, TensorRT 11.3.0.99), under `nice -n 19`, one build at a time,
never in the perception unit's venv and never in its process.

    nice -n 19 <bench-venv>/bin/python -m perception.object_plans all \\
        --weights yoloe-26s-seg.pt --encoder mobileclip2_b.ts \\
        --bpe <clip>/bpe_simple_vocab_16e6.txt.gz --seed <old>.classes.json \\
        --out ~/models/hexapod/702b

What it writes into `--out`, each with its sha256 in `deploy/models.md`:

  * `yoloe26s_tpe160.onnx` / `.plan` / `.classes.json` -- YOLOE-26 s with the
    class list as a GRAPH INPUT, `text_feats [1, 160, 512]`. ultralytics' own
    exporter cannot do it (it fuses the text head first, `m.fuse(model.pe)`),
    so `YOLOEModel.predict(images, tpe=text_feats)` is wrapped unfused and
    traced, which is 702's `exportb`, verbatim in effect. The sidecar names
    the slots and the seed list.
  * `mobileclip2_b_text16.onnx` / `.plan` -- the TorchScript text encoder,
    exported at a fixed batch of `text_encoder.ENCODER_BATCH`.
  * `bpe_simple_vocab_16e6.txt.gz` -- CLIP's merges, copied.
  * `yoloe26s_tpe160.seed.npz` -- the seed list's features, encoded through
    the EXPORTED encoder and this package's tokenizer (so the seed is what
    the live path would compute), for the first tick before any encode.

The plans are built by `onnx_runtimes.build_engine`, the one builder this
package has; the plan is tied to the box's GPU, driver and TensorRT.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from .text_encoder import (
    BPE_NAME,
    CONTEXT_LENGTH,
    ENCODER_BATCH,
    ENCODER_NAME,
    ClipTokenizer,
    TextEncoder,
)

#: The detector graph's name and its slot count. 160 is a limit of the plan:
#: 702 measured +0.86 ms a frame for it on gx10-1 (`bench/702/raw/route-b.json`)
#: against +0.46 at 40, and `vocabulary.SLOT_SHARES` is how it is spent.
DETECTOR_NAME = "yoloe26s_tpe160"
SLOTS = 160
IMGSZ = 640
OPSET = 17


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def export_detector(weights: Path, out: Path, *, slots: int = SLOTS) -> Path:
    """702's `exportb`: the unfused head, `predict(images, tpe=text_feats)`."""
    import torch
    from ultralytics import YOLOE
    from ultralytics.nn.modules import C2f
    from ultralytics.nn.modules.head import Detect

    net = YOLOE(str(weights)).model.eval().float()
    net.fuse(verbose=False)
    for mod in net.modules():
        if isinstance(mod, Detect):
            mod.export, mod.format, mod.dynamic, mod.shape = True, "onnx", False, None
        elif isinstance(mod, C2f):
            mod.forward = mod.forward_split

    class Wrap(torch.nn.Module):
        def __init__(self, n):
            super().__init__()
            self.n = n

        def forward(self, images, text_feats):
            return self.n.predict(images, tpe=text_feats)

    path = out / f"{DETECTOR_NAME}.onnx"
    torch.onnx.export(Wrap(net), (torch.zeros(1, 3, IMGSZ, IMGSZ), torch.randn(1, slots, 512)),
                      str(path), opset_version=OPSET, input_names=["images", "text_feats"],
                      output_names=["output0", "output1"], dynamo=False)
    import onnx
    import onnxslim

    onnx.save(onnxslim.slim(onnx.load(str(path))), str(path))
    return path


def eager_text_encoder(encoder_ts: Path):
    """The TorchScript encoder rebuilt as an eager module from its own constants.

    WHY. `torch.onnx.export` refuses the shipped TorchScript ("ONNX export of
    transpose for tensor of unknown rank", at its `unflatten`), frozen or
    traced. The file is a traced CLIP text transformer whose weights are graph
    CONSTANTS (no state dict): `c0` the token embedding, `c1` the positions,
    `c4` the head count, `c7` the additive causal mask, then twelve constants a
    layer (ln_1, in_proj, out_proj, ln_2, c_fc, c_proj, each weight and bias,
    weights already transposed for `x @ W`), then ln_final and the projection.
    The rebuild reads them in the order the code first names them, and its
    output is checked against the TorchScript's on every name in 702's list
    (`bench/702b/raw/encoder-parity.json`).
    """
    import re as _re

    import torch

    ts = torch.jit.load(str(encoder_ts), map_location="cpu").eval()
    code, consts = ts.code_with_constants
    order: list[str] = []
    for name in _re.findall(r"CONSTANTS\.(c\d+)", code):
        if name not in order:
            order.append(name)
    c = [consts.const_mapping[n] for n in order]
    embed, pos, heads, mask = c[0], c[1], int(c[4]), c[7]
    layer0 = [c[2], c[3], c[5], c[6], *c[8:16]]
    rest = c[16:-3]
    layers = [layer0] + [rest[i:i + 12] for i in range(0, len(rest), 12)]
    ln_f_w, ln_f_b, proj = c[-3], c[-2], c[-1]

    class Eager(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.embed = torch.nn.Parameter(embed.float(), requires_grad=False)
            self.pos = torch.nn.Parameter(pos.float(), requires_grad=False)
            self.register_buffer("mask", mask.float()[0, 0])
            self.layers = torch.nn.ParameterList(
                [torch.nn.Parameter(t.float(), requires_grad=False) for lay in layers for t in lay])
            self.n_layers = len(layers)
            self.heads = heads
            self.ln_f_w = torch.nn.Parameter(ln_f_w.float(), requires_grad=False)
            self.ln_f_b = torch.nn.Parameter(ln_f_b.float(), requires_grad=False)
            self.proj = torch.nn.Parameter(proj.float(), requires_grad=False)

        def forward(self, tokens):
            fn = torch.nn.functional
            b, n = tokens.shape
            x = self.embed[tokens.long()] + self.pos[:n]
            d = x.shape[-1]
            hd = d // self.heads
            for i in range(self.n_layers):
                (l1w, l1b, wi, bi, wo, bo, l2w, l2b, w1, b1, w2, b2) = list(
                    self.layers[12 * i:12 * i + 12])
                h = fn.layer_norm(x, (d,), l1w, l1b)
                qkv = h @ wi + bi
                q, k, v = qkv.split(d, dim=-1)
                q = q.reshape(b, n, self.heads, hd).transpose(1, 2)
                k = k.reshape(b, n, self.heads, hd).transpose(1, 2)
                v = v.reshape(b, n, self.heads, hd).transpose(1, 2)
                att = (q @ k.transpose(-1, -2)) / (hd ** 0.5) + self.mask[:n, :n]
                o = (att.softmax(-1) @ v).transpose(1, 2).reshape(b, n, d)
                x = x + (o @ wo + bo)
                h = fn.layer_norm(x, (d,), l2w, l2b)
                x = x + (fn.gelu(h @ w1 + b1) @ w2 + b2)
            x = fn.layer_norm(x, (d,), self.ln_f_w, self.ln_f_b)
            idx = tokens.float().argmax(-1)
            pooled = x[torch.arange(b), idx]
            out = pooled @ self.proj
            return out / out.norm(dim=-1, keepdim=True)

    return Eager().eval(), ts


def export_text_encoder(encoder_ts: Path, out: Path) -> Path:
    """The MobileCLIP2-B text encoder at a fixed batch (`eager_text_encoder`)."""
    import torch

    enc, _ts = eager_text_encoder(encoder_ts)
    path = out / f"{ENCODER_NAME}.onnx"
    tokens = torch.zeros(ENCODER_BATCH, CONTEXT_LENGTH, dtype=torch.int32)
    tokens[:, 0], tokens[:, 1] = 49406, 49407
    torch.onnx.export(enc, (tokens,), str(path), opset_version=OPSET,
                      input_names=["tokens"], output_names=["feats"], dynamo=False)
    return path


def write_sidecar(out: Path, seed: list[str], *, slots: int = SLOTS) -> Path:
    path = out / f"{DETECTOR_NAME}.classes.json"
    path.write_text(json.dumps({
        "imgsz": IMGSZ, "text_feats": {"slots": slots, "dim": 512},
        "seed": seed, "classes": seed,
        "note": "class list is a graph input; `seed` is the list before any tier exists",
    }, indent=1))
    return path


def write_seed(out: Path, seed: list[str]) -> Path:
    import numpy as np

    enc = TextEncoder(model_dir=out)
    feats = enc.encode(seed)
    enc.close()
    path = out / f"{DETECTOR_NAME}.seed.npz"
    np.savez(path, names=np.asarray(seed), feats=feats.astype(np.float32))
    return path


def main(argv: list[str] | None = None) -> int:
    from .onnx_runtimes import build_engine

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=("export", "build", "seed", "all"))
    ap.add_argument("--weights", type=Path)
    ap.add_argument("--encoder", type=Path)
    ap.add_argument("--bpe", type=Path)
    ap.add_argument("--seed", type=Path, help="a classes.json whose `classes` seed the list")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    record: dict[str, str] = {}
    if a.step in ("export", "all"):
        export_detector(a.weights, a.out)
        export_text_encoder(a.encoder, a.out)
        shutil.copyfile(a.bpe, a.out / BPE_NAME)
        ClipTokenizer.from_file(a.out / BPE_NAME)
    if a.step in ("build", "all"):
        for name in (DETECTOR_NAME, ENCODER_NAME):
            build_engine(a.out / f"{name}.onnx")
    if a.step in ("seed", "all"):
        seed = [c for c in json.loads(a.seed.read_text())["classes"]]
        write_sidecar(a.out, seed)
        write_seed(a.out, seed)
    for p in sorted(a.out.iterdir()):
        if p.is_file():
            record[p.name] = sha256(p)
    print(json.dumps(record, indent=1))
    return 0


if __name__ == "__main__":  # pragma: no cover - offline, on gx10-1
    raise SystemExit(main())
