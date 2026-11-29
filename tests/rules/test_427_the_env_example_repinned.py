"""427 part (2): `deploy/brain.env.example` is repinned to the live Qwen.

Brief `docs/tasks/427-no-bare-engine-name-the-env-example-repinned.md`: the
example names `qwen38-flash` and the lock label that engine's files carry in
`deploy/models.lock` (`tier-a`), carries no `gemma4`, and cites no
section of the live tool registry's old path that 401 moved to
`docs/rules/archive/tools-rrrobot-2026-09-06.md` (T2, T3, section 7).
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess

import pytest
from brain.app import MODELS_LOCK_TIER_A_LABEL

from brain import app as brain_app
from brain import row_keys as rk
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
EXAMPLE = (REPO / "deploy/brain.env.example").read_text(encoding="utf-8")
ARCHIVE = "docs/rules/archive/tools-rrrobot-2026-09-06.md"


def test_the_example_carries_no_gemma4():
    hits = [n for n, line in enumerate(EXAMPLE.splitlines(), 1) if "gemma4" in line.lower()]
    assert hits == [], f"deploy/brain.env.example lines naming gemma4: {hits}"


@pytest.mark.parametrize("line", [
    "BRAIN_PREFIX_BLOCK=1600", "BRAIN_HISTORY_MAX_BLOCKS=8",
    "BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS=4"])
def test_427_the_example_carries_the_live_qwen_block_and_history_spans(line):
    """docs/results/395-gemma4-nvfp4a16.md:195 records the Qwen values the
    swap moved off: 1600, 8, and the backstop's default 4; `live_plan.py`'s
    Qwen spec has `expected_block=1600`."""
    assert "\n" + line + "\n" in EXAMPLE


def test_the_example_pins_the_live_qwen_and_its_lock_label():
    assert "\nBRAIN_ENGINE_CONTAINER=qwen38-flash\n" in EXAMPLE
    assert f"\nBRAIN_TIER_A_LOCK_LABEL={MODELS_LOCK_TIER_A_LABEL}\n" in EXAMPLE
    labels = {ln.split("\t")[4] for ln in
              (REPO / "deploy/models.lock").read_text(encoding="utf-8").splitlines()
              if ln and not ln.startswith("#") and ln.count("\t") >= 4}
    assert MODELS_LOCK_TIER_A_LABEL in labels


def test_no_tools_md_section_the_archive_now_owns():
    stale = re.findall(r"docs/rules/tools\.md (?:T\d+|section \d+)", EXAMPLE)
    assert stale == [], stale
    assert (REPO / ARCHIVE).is_file()
    archive = (REPO / ARCHIVE).read_text(encoding="utf-8")
    for cite in ("T2", "T3", "section 7"):
        assert f"{ARCHIVE} {cite}" in EXAMPLE, cite
    assert "| T2 |" in archive and "| T3 |" in archive and "\n## 7. web" in archive


# ------------------------------------------- 427 (a): the lock's tier-a container
#
# Planning's decision 427 (a): `deploy/models.lock`'s `tier-a` lines carry the
# container that serves them as an eighth tab-separated column. The brain reads
# `BRAIN_ENGINE_CONTAINER` from its env, else that column, else refuses to
# start naming the variable; `/health.engine.container_source` says which.
# `tools/engine_pin.py` falls back to the same column, its exit codes kept.


PIN = REPO / "tools/engine_pin.py"
CHECK_MODELS = REPO / "deploy/check-models.sh"


def _lock(tmp_path: pathlib.Path, container: str | None, label: str = "tier-a",
          name: str = "models.lock") -> pathlib.Path:
    """A two-line lock over real files, the eighth column set or absent."""
    lines = ["# hexapod-models-lock/1"]
    for i in range(2):
        f = tmp_path / f"w{i}.bin"
        f.write_bytes(b"x" * (i + 1))
        cols = [str(f), "-", str(i + 1), "req", label, f.name, str(f)]
        if container is not None:
            cols.append(container)
        lines.append("\t".join(cols))
    p = tmp_path / name
    p.write_text("\n".join(lines) + "\n")
    return p


@pytest.fixture
def _no_engine_env(monkeypatch):
    monkeypatch.delenv("BRAIN_ENGINE_CONTAINER", raising=False)
    monkeypatch.delenv("BRAIN_TIER_A_LOCK_LABEL", raising=False)


def test_427_the_real_lock_names_the_live_container_on_every_tier_a_line():
    rows = [ln.split("\t") for ln in
            (REPO / "deploy/models.lock").read_text(encoding="utf-8").splitlines()
            if ln and not ln.startswith("#")]
    tier_a = [r for r in rows if len(r) >= 5 and r[4] == "tier-a"]
    assert len(tier_a) == 50
    assert {r[7] if len(r) > 7 else None for r in tier_a} == {"qwen38-flash"}
    assert all(len(r) <= 7 for r in rows if len(r) >= 5 and r[4] != "tier-a")
    assert brain_app.lock_engine_container(REPO / "deploy/models.lock") == "qwen38-flash"


def test_427_unset_env_and_a_lock_container_yield_the_lock_name_and_lock(
        tmp_path, monkeypatch, _no_engine_env):
    monkeypatch.setattr(brain_app, "MODELS_LOCK_PATH", _lock(tmp_path, "engine-from-lock"))
    config = brain_app.Config.from_env({})
    assert (config.engine_container, config.engine_container_source) == (
        "engine-from-lock", "lock")


def test_427_a_set_env_wins_and_says_env(tmp_path, monkeypatch):
    monkeypatch.setattr(brain_app, "MODELS_LOCK_PATH", _lock(tmp_path, "engine-from-lock"))
    config = brain_app.Config.from_env({"BRAIN_ENGINE_CONTAINER": "from-env"})
    assert (config.engine_container, config.engine_container_source) == ("from-env", "env")
    empty = brain_app.Config.from_env({"BRAIN_ENGINE_CONTAINER": ""})
    assert (empty.engine_container, empty.engine_container_source) == (None, "env")


def test_427_no_literal_fallback_in_the_brain():
    src = (REPO / "brain/src/brain/app.py").read_text(encoding="utf-8")
    assert 'get("BRAIN_ENGINE_CONTAINER", "' not in src


@pytest.mark.parametrize("case", ["no-column", "no-lock", "other-label"])
def test_427_unset_env_and_no_lock_container_refuses_naming_the_variable(
        tmp_path, monkeypatch, _no_engine_env, case):
    lock = {"no-column": lambda: _lock(tmp_path, None),
            "no-lock": lambda: tmp_path / "absent.lock",
            "other-label": lambda: _lock(tmp_path, "x", label="tier-a-other")}[case]()
    monkeypatch.setattr(brain_app, "MODELS_LOCK_PATH", lock)
    monkeypatch.setenv("BRAIN_TIER_A_URL", "http://127.0.0.1:9000")
    monkeypatch.setenv("BRAIN_TIER_B_URL", "http://127.0.0.1:9004")
    args = argparse.Namespace(
        env_file="/nonexistent/427-no-such-env-file", host=None, port=None, store=None,
        store_socket=None, prompts=None, tier_a_url=None, tier_b_url=None, session=None,
        log_level=None, no_align=False, debug_frames=False)
    with pytest.raises(brain_app.BrainUnconfigured) as exc:
        brain_app.config_from(args)
    msg = str(exc.value)
    assert "BRAIN_ENGINE_CONTAINER" in msg and "\n" not in msg


def test_427_health_engine_container_source_is_held_equal_to_its_declaration(
        tmp_path, monkeypatch, _no_engine_env):
    monkeypatch.setattr(brain_app, "MODELS_LOCK_PATH", _lock(tmp_path, "engine-from-lock"))
    for env, source in (({}, "lock"), ({"BRAIN_ENGINE_CONTAINER": "e"}, "env")):
        health = brain_app.Brain(brain_app.Config.from_env(env)).health()
        assert set(health) == set(rk.HEALTH_WRITES)
        assert set(health["engine"]) == set(rk.HEALTH_ENGINE_KEYS)
        assert health["engine"]["container_source"] == source


def _pin(env_file: pathlib.Path, lock: pathlib.Path) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", str(PIN), "--env-file", str(env_file), "--lock", str(lock)],
                          capture_output=True, text=True,
                          env={k: v for k, v in os.environ.items() if k != "BRAIN_ENV_FILE"})


def test_427_engine_pin_falls_back_to_the_lock_and_keeps_its_exit_codes(tmp_path):
    lock = _lock(tmp_path, "engine-from-lock")
    no_key = tmp_path / "no-key.env"
    no_key.write_text("BRAIN_TOKEN=decoy-427\n")
    got = _pin(no_key, lock)
    assert (got.returncode, got.stdout) == (0, "engine-from-lock\n"), got.stderr
    assert "decoy-427" not in got.stdout + got.stderr
    empty = tmp_path / "empty.env"
    empty.write_text("BRAIN_ENGINE_CONTAINER=\n")
    assert (_pin(empty, lock).returncode, _pin(empty, lock).stdout) == (4, "")
    named = tmp_path / "named.env"
    named.write_text("BRAIN_ENGINE_CONTAINER=from-env\n")
    assert _pin(named, lock).stdout == "from-env\n"
    (tmp_path / "b").mkdir()
    for refused in (_pin(no_key, _lock(tmp_path / "b", None)),
                    _pin(no_key, tmp_path / "absent.lock"),
                    _pin(tmp_path / "absent.env", lock)):
        assert (refused.returncode, refused.stdout) == (2, ""), refused
        assert "REFUSED" in refused.stderr


def test_427_engine_pin_reads_the_real_lock_by_default(tmp_path):
    no_key = tmp_path / "no-key.env"
    no_key.write_text("BRAIN_TOKEN=decoy-427\n")
    got = subprocess.run(["python3", str(PIN), "--env-file", str(no_key)],
                         capture_output=True, text=True)
    assert (got.returncode, got.stdout) == (0, "qwen38-flash\n"), got.stderr


def test_427_check_models_accepts_the_eighth_column(tmp_path):
    lock = _lock(tmp_path, "engine-from-lock")
    got = subprocess.run(["bash", str(CHECK_MODELS), "--lock", str(lock)],
                         capture_output=True, text=True)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "FAIL" not in got.stdout + got.stderr


def test_427_lock_tier_a_still_reads_the_real_lock():
    out = brain_app.lock_tier_a(REPO / "deploy/models.lock")
    assert out["error"] is None and out["files"] == 50 and len(out["repos"]) == 1


# ------------------------------------- 427 (a): the generator keeps the container


def _gen():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen_models_lock_427",
                                                  REPO / "deploy/gen-models-lock.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_427_a_regenerated_lock_carries_tier_a_s_container(tmp_path):
    """A fixture manifest, no hashing, no real model directory: the container is
    the manifest entry's own key, beside its label, and only that label's lines
    carry the eighth column."""
    gen = _gen()
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "config.json").write_text("{}")
    manifest = {"schema": gen.SCHEMA, "hf_home": str(tmp_path / "hf"), "models": [], "files": [
        {"label": "tier-a", "container": "engine-from-manifest", "required": True,
         "root": str(tmp_path / "a"), "include": ["config.json"]},
        {"label": "tier-b", "required": True, "root": str(tmp_path / "b")}]}
    records, notes = gen.collect(manifest, do_hash=False, verbose=False)
    lock = tmp_path / "models.lock"
    lock.write_text(gen.render_lock(records, manifest, notes))
    rows = {r[4]: r for r in (ln.split("\t") for ln in lock.read_text().splitlines()
                               if ln and not ln.startswith("#"))}
    assert rows["tier-a"][7:] == ["engine-from-manifest"]
    assert len(rows["tier-b"]) == 7
    assert brain_app.lock_engine_container(lock) == "engine-from-manifest"


def test_427_the_manifest_and_the_lock_name_the_same_tier_a_container():
    gen = _gen()
    manifest = gen.read_manifest((REPO / "deploy/models.md").read_text(encoding="utf-8"))
    entries = [e for e in manifest["models"] + manifest["files"] if e["label"] == "tier-a"]
    assert entries and {e.get("container") for e in entries} == {
        brain_app.lock_engine_container(REPO / "deploy/models.lock")} == {"qwen38-flash"}
