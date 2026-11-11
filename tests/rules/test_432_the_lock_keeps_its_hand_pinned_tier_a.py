"""432 part (2): `deploy/gen-models-lock.py` keeps the hand-pinned tier-a lines.

Brief `docs/tasks/432-four-small-findings-from-the-425-to-431-landings.md`:
`deploy/models.lock`'s `tier-a` lines are pinned by hand (427's eighth
`container` column included). A regeneration leaves them byte-identical
instead of replacing them, and refuses with one line when the hand-pinned
entry and the generator's own differ on path or sha256.

FIXTURES ONLY: a manifest and a lock in `tmp_path`, a few bytes of "model";
no real model directory is read or hashed, and nothing touches the network.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def gen():
    spec = importlib.util.spec_from_file_location("gen_models_lock_432",
                                                  REPO / "deploy/gen-models-lock.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fixture(tmp_path: pathlib.Path, gen, *, pinned_sha: str | None = None,
             pinned_root: pathlib.Path | None = None) -> tuple[pathlib.Path, list[str]]:
    """A models.md with a two-label manifest, its files, and a lock whose
    tier-a lines carry a hand-pinned trailing column the generator does not."""
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        (d / "config.json").write_bytes(b'{"fixture": true}\n')
    manifest = {"schema": gen.SCHEMA, "hf_home": str(tmp_path / "hf"), "models": [],
                "files": [{"label": "tier-a", "container": "engine-from-manifest",
                           "required": True, "root": str(a), "include": ["config.json"]},
                          {"label": "tier-b", "required": True, "root": str(b)}]}
    md = tmp_path / "models.md"
    md.write_text("# fixture\n\n## Machine-readable manifest (fixture)\n\n```json\n"
                  + json.dumps(manifest, indent=2) + "\n```\n", encoding="utf-8")
    sha = pinned_sha or hashlib.sha256((a / "config.json").read_bytes()).hexdigest()
    root = pinned_root or a
    pinned = ["\t".join([str(root / "config.json"), sha, "18", "req", "tier-a",
                         "config.json", "/hand/pinned/blob/config.json", "qwen38-flash"])]
    lock = tmp_path / "models.lock"
    lock.write_text("# hexapod-models-lock/1\n# hand-edited\n" + "\n".join(pinned)
                    + "\n" + "\t".join([str(b / "stale"), "-", "1", "req", "tier-b",
                                        "stale", str(b / "stale")]) + "\n", encoding="utf-8")
    return md, pinned


def _run(gen, monkeypatch, md, *argv: str) -> int:
    monkeypatch.setattr(gen, "MODELS_MD", md)
    monkeypatch.setattr(gen, "LOCK", md.parent / "models.lock")
    monkeypatch.setattr(sys, "argv", ["gen-models-lock.py", *argv])
    return gen.main()


def test_a_regeneration_leaves_the_hand_pinned_tier_a_lines_byte_identical(
        tmp_path, gen, monkeypatch):
    md, pinned = _fixture(tmp_path, gen)
    assert _run(gen, monkeypatch, md) == 0
    lines = (tmp_path / "models.lock").read_text(encoding="utf-8").splitlines()
    rows = [ln for ln in lines if ln and not ln.startswith("#")]
    assert [ln for ln in rows if ln.split("\t")[4] == "tier-a"] == pinned
    assert [ln.split("\t")[5] for ln in rows if ln.split("\t")[4] == "tier-b"] == [
        "config.json"], "every other label is still regenerated"


def test_a_differing_sha256_is_refused_in_one_line(tmp_path, gen, monkeypatch, capsys):
    md, _ = _fixture(tmp_path, gen, pinned_sha="0" * 64)
    before = (tmp_path / "models.lock").read_bytes()
    assert _run(gen, monkeypatch, md) == 1
    lines = capsys.readouterr().err.splitlines()
    err = [ln for ln in lines if ln.startswith("gen-models-lock:")]
    assert err and lines[-1] == err[-1], "the refusal is the run's last, and one, line"
    assert len(err) == 1 and "sha256" in err[0] and "tier-a/config.json" in err[0], err
    assert (tmp_path / "models.lock").read_bytes() == before, "nothing is written"


def test_a_differing_path_is_refused_in_one_line(tmp_path, gen, monkeypatch, capsys):
    md, _ = _fixture(tmp_path, gen, pinned_root=tmp_path / "elsewhere")
    assert _run(gen, monkeypatch, md, "--no-hash") == 1
    lines = capsys.readouterr().err.splitlines()
    err = [ln for ln in lines if ln.startswith("gen-models-lock:")]
    assert err and lines[-1] == err[-1], "the refusal is the run's last, and one, line"
    assert len(err) == 1 and "path" in err[0] and "tier-a/config.json" in err[0], err
