#!/usr/bin/env python3
"""Export AdaFace IR-101 MS1MV2 to ONNX. Task 31 Part B.1.

WHICH EMBEDDER, AND WHY THIS ONE. `docs/tasks/31-head-perception-slice-1.md`
Part B.1 says "ArcFace embeddings for identity"; `docs/rules/perception.md`
section 11 ("Models as they exist") says the embedder is **AdaFace IR-101
MS1MV2**, "112x112 ArcFace-aligned tiles, 512-d L2-normalized". The two are not
in conflict once read together: "ArcFace" in the brief names the *alignment* --
the 5-point canonical 112x112 template that `align.py` warps to, which rules
section 3 also calls "the 5 ArcFace landmarks" -- and the *model* is AdaFace.
The rules file is the specification this slice implements against (the brief
says so in its own Part A preamble), so AdaFace is what is exported here. The
resolution is written up in `docs/results/31-head-perception-slice-1.md`.

SOURCE. The AdaFace author's own CVLface release of the MS1MV2 IR-101 weights:

    repo      https://huggingface.co/minchul/cvlface_adaface_ir101_ms1mv2
    revision  afdb94f8190f4cd8ea1467258ce65f1d76033b63
    weights   pretrained_model/model.pt
    arch      models/iresnet/model.py (IR_101, input 112x112, output 512)

`config.json` and `pretrained_model/model.yaml` in that revision give the
pre-processing exactly: `color_space: RGB`, `input_size: [3,112,112]`, and the
README's own snippet `Normalize(mean=[0.5]*3, std=[0.5]*3)` -- so the tensor is
RGB in [-1, 1]. `BaseModel.__init__` sets `input_color_flip` only when
`color_space == 'BGR'`, so for this checkpoint the network consumes RGB with no
flip; that is why `embed_faces.py` does not flip channels.

WHAT IS EXPORTED. Two graphs, because rules 11 says "hflip TTA on, fixed batch
of 2": a batch-2 graph (one tile and its mirror) and a dynamic-batch graph. The
batch-2 graph is the one TensorRT gets -- a fixed profile is the cheapest engine
and it is exactly the shape the TTA path uses.

Run:
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/export_adaface.py \
        --src ~/models/hexapod/31/adaface_src \
        --out ~/models/hexapod/31
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import types
from pathlib import Path


def _stub_unused_imports() -> None:
    """`models/iresnet/model.py` imports `fvcore` for a `__main__` FLOP count we
    never run, and `models/iresnet/__init__.py` imports torchvision transforms
    we never build. Neither is needed to construct IR_101 and neither is
    installed; stubbing them is honest and keeps the export venv small."""
    fvcore = types.ModuleType("fvcore")
    nn_mod = types.ModuleType("fvcore.nn")
    nn_mod.flop_count = lambda *a, **k: ({}, {})
    fvcore.nn = nn_mod
    sys.modules.setdefault("fvcore", fvcore)
    sys.modules.setdefault("fvcore.nn", nn_mod)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="the downloaded HF revision")
    ap.add_argument("--out", required=True)
    ap.add_argument("--opset", type=int, default=17)
    args = ap.parse_args()

    src = Path(os.path.expanduser(args.src))
    out = Path(os.path.expanduser(args.out))
    out.mkdir(parents=True, exist_ok=True)

    _stub_unused_imports()
    sys.path.insert(0, str(src))
    import torch  # noqa: E402

    # Loaded by file path, NOT as `models.iresnet.model`: that package's
    # `__init__.py` imports `torchvision.transforms` for train/test transforms
    # this export never builds, and `models/base/__init__.py` pulls in
    # `omegaconf`. `models/iresnet/model.py` itself imports only torch, numpy
    # and the stubbed `fvcore`, so the architecture comes in clean.
    import importlib.util
    arch_path = src / "models" / "iresnet" / "model.py"
    spec = importlib.util.spec_from_file_location("adaface_iresnet", arch_path)
    arch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(arch)
    IR_101 = arch.IR_101

    net = IR_101(input_size=(112, 112), output_dim=512)
    ckpt = src / "pretrained_model" / "model.pt"
    state = torch.load(ckpt, map_location="cpu", weights_only=True)
    # The checkpoint is `IResNetModel`'s state dict, whose backbone lives under
    # `net.`; IR_101 IS that backbone, so the prefix comes off.
    stripped = {k[len("net."):]: v for k, v in state.items() if k.startswith("net.")}
    missing, unexpected = net.load_state_dict(stripped, strict=False)
    report = {
        "checkpoint": str(ckpt),
        "checkpoint_sha256": sha256(ckpt),
        "keys_in_checkpoint": len(state),
        "keys_after_prefix_strip": len(stripped),
        "missing": list(missing),
        "unexpected": list(unexpected),
    }
    if missing or unexpected:
        # Not fatal by itself (num_batches_tracked buffers are expected), but it
        # is recorded rather than swallowed.
        print("state_dict mismatch:", json.dumps(report, indent=2), file=sys.stderr)
    net.eval()

    written = []
    for name, batch, dynamic in (
        ("adaface_ir101_ms1mv2_b2.onnx", 2, None),
        ("adaface_ir101_ms1mv2_dyn.onnx", 1, {"tile": {0: "n"}, "embedding": {0: "n"}}),
    ):
        path = out / name
        dummy = torch.zeros(batch, 3, 112, 112, dtype=torch.float32)
        torch.onnx.export(
            net, (dummy,), str(path),
            input_names=["tile"], output_names=["embedding"],
            opset_version=args.opset, dynamic_axes=dynamic,
            do_constant_folding=True, dynamo=False,
        )
        with torch.no_grad():
            ref = net(dummy).numpy()
        written.append({
            "path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size,
            "batch": batch, "dynamic": bool(dynamic),
            "torch_reference_output_shape": list(ref.shape),
        })
        print("wrote", path)

    report["outputs"] = written
    report["versions"] = {
        "torch": torch.__version__,
        "python": sys.version.split()[0],
        "opset": args.opset,
    }
    report["source"] = {
        "repo": "https://huggingface.co/minchul/cvlface_adaface_ir101_ms1mv2",
        "revision": "afdb94f8190f4cd8ea1467258ce65f1d76033b63",
        "arch_file": "models/iresnet/model.py::IR_101",
        "preprocess": "RGB, 112x112, (x/255 - 0.5) / 0.5",
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
