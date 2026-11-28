"""Task 119 Part C: `POST /voices` and `GET /voices` on the speech box's server.

`deploy/tts-qwen3-vc/run_server.py` is imported for real and driven through its
own app (`tests/deploy/tts_server.py`). The one stand-in is upstream's
`openai_server`, which exists only in the image, and none of the routes under
test call into it, so the stand-in cannot make them pass.
"""

from __future__ import annotations

import base64
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.deploy.tts_server import KEY, clip, load_server, load_voice_store, seed_store

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def served(tmp_path, monkeypatch):
    root = tmp_path / "store"
    seed_store(root)
    mod = load_server(monkeypatch, root, KEY)
    # Not `with`: that runs the lifespan, which is the CUDA warmup against
    # upstream's model. These routes need no startup, so none is run.
    yield TestClient(mod.openai_server.app), root, mod


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {KEY}"}


def body(voice: str = "sam", text: str = "words of the clip", audio: bytes | None = None,
         **extra: Any) -> dict[str, Any]:
    audio = clip() if audio is None else audio
    return {"id": voice, "ref_text": text, "audio_b64": base64.b64encode(audio).decode(), **extra}


def snapshot(root: Path) -> dict[str, bytes]:
    files = sorted(p for p in root.rglob("*") if p.is_file())
    return {str(p.relative_to(root)): p.read_bytes() for p in files}


def test_a_clone_lands_in_the_store_the_engine_reads(served) -> None:
    client, root, _mod = served
    audio = clip(0.5, 3)
    r = client.post("/voices", headers=auth(), json=body(audio=audio))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["voice"] == "sam" and out["bytes"] == len(audio)
    assert out["ref_text_chars"] == len("words of the clip") and out["replaced"] is False
    # TASK 119 WINDOW 2 MEASURED THE OPPOSITE, so this assertion inverted.
    # `speakable_now: False` and the `restart` advice were a guess about
    # upstream that results 119 settled: a voice registered after startup spoke
    # IMMEDIATELY, verified against a determinism control (the same text in the
    # default voice twice, byte-identical, so the new voice's different bytes
    # meant it was really used and not a silent fallback). Upstream's
    # `openai_server` re-reads its voice table, so no restart is needed and the
    # reply must not ask for one.
    assert out["speakable_now"] is True
    assert "restart" not in out, out
    entry = json.loads((root / "voices.json").read_text())["sam"]
    stem = entry["ref_audio"].rsplit("/", 1)[-1][:-4]
    assert entry["ref_audio"] == f"/voices/{stem}.wav"
    assert entry["speaker_embeddings"] == f"/config/speakers/{stem}.pt"
    # 674b: stored with PAD_S of silence after it (tests/deploy/test_674_...)
    assert (root / f"{stem}.wav").read_bytes() == _mod.voice_store.pad_clip(audio, 0.3)[0]
    assert entry["ref_text"] == "words of the clip"
    # the robot's own voice is untouched
    assert json.loads((root / "voices.json").read_text())["ref_voice"]["seed"] == 1234
    listed = client.get("/voices", headers=auth()).json()
    assert [v["voice"] for v in listed["voices"]] == ["ref_voice", "sam"]
    assert listed["orphans"] == []


@pytest.mark.parametrize(("payload", "status"), [
    (body(voice="Sam"), 422),                         # outside the slug
    (body(voice="../x"), 422),
    (body(voice="a" * 65), 422),
    (body(voice=7), 422),
    (body(text="   "), 422),                          # no words, no embedding
    (body(audio=b"RIFF" + b"\0" * 60), 422),          # not WAVE
    (body(audio=b""), 422),
    ({**body(), "audio_b64": "not base64!"}, 422),
    (body(voice="ref_voice", replace=True), 409),     # the robot's own voice
])
def test_a_refused_clone_writes_nothing(served, payload, status) -> None:
    client, root, _mod = served
    before = snapshot(root)
    r = client.post("/voices", headers=auth(), json=payload)
    assert r.status_code == status, r.text
    assert snapshot(root) == before


def test_an_existing_voice_is_replaced_only_when_asked_and_the_old_files_stay(served) -> None:
    client, root, _mod = served
    first, second = clip(0.5, 1), clip(0.5, 2)
    assert client.post("/voices", headers=auth(), json=body(audio=first)).status_code == 200
    old = json.loads((root / "voices.json").read_text())["sam"]
    (root / "speakers" / old["speaker_embeddings"].rsplit("/", 1)[-1]).write_bytes(b"old .pt")
    before = snapshot(root)
    again = client.post("/voices", headers=auth(), json=body(audio=second))
    assert again.status_code == 409 and snapshot(root) == before
    r = client.post("/voices", headers=auth(), json=body(audio=second, replace=True))
    assert r.status_code == 200 and r.json()["replaced"] is True
    new = json.loads((root / "voices.json").read_text())["sam"]
    assert new["ref_audio"] != old["ref_audio"]
    assert new["speaker_embeddings"] != old["speaker_embeddings"]
    # Nothing the running server's view names was written or removed.
    for name, data in before.items():
        if name != "voices.json":
            assert (root / name).read_bytes() == data, name
    assert client.get("/voices", headers=auth()).json()["orphans"] == [
        old["ref_audio"].rsplit("/", 1)[-1]]


def test_only_a_boolean_true_replaces(served) -> None:
    client, _root, _mod = served
    assert client.post("/voices", headers=auth(), json=body()).status_code == 200
    for truthy_but_not_true in ("yes", 1, "true"):
        r = client.post("/voices", headers=auth(), json=body(audio=clip(0.3, 9),
                                                             replace=truthy_but_not_true))
        assert r.status_code == 409, truthy_but_not_true


def test_the_key_is_required_and_a_server_without_one_refuses_writes(tmp_path, monkeypatch) -> None:
    root = tmp_path / "store"
    seed_store(root)
    before = snapshot(root)
    keyed = TestClient(load_server(monkeypatch, root, KEY).openai_server.app)
    assert keyed.post("/voices", json=body()).status_code == 401
    assert keyed.post("/voices", headers={"Authorization": "Bearer wrong"},
                      json=body()).status_code == 401
    # The middleware is OFF without a key; the route refuses writes by itself.
    unkeyed = TestClient(load_server(monkeypatch, root, "").openai_server.app)
    r = unkeyed.post("/voices", json=body())
    assert r.status_code == 403 and "TTS_API_KEY" in r.json()["error"]
    assert snapshot(root) == before


def test_an_oversized_body_is_refused_before_it_is_read(served) -> None:
    client, root, mod = served
    before = snapshot(root)
    r = client.post("/voices", headers={**auth(), "Content-Type": "application/json",
                                        "Content-Length": str(mod._MAX_BODY + 1)},
                    content=b"{}" + b" " * (mod._MAX_BODY - 1))
    assert r.status_code == 413 and snapshot(root) == before


def test_a_failed_voices_json_write_leaves_the_store_as_it_was(tmp_path, monkeypatch) -> None:
    store = load_voice_store()
    root = tmp_path / "store"
    seed_store(root)
    before = snapshot(root)
    real = store._atomic_write

    def fail_on_json(path: Path, data: bytes) -> None:
        if path.name == "voices.json":
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(store, "_atomic_write", fail_on_json)
    with pytest.raises(OSError):
        store.register(root, "sam", "words", clip())
    assert snapshot(root) == before


def test_the_write_shares_voice_seeds_lock(served) -> None:
    """`/voice-seed` and `/voices` both rewrite voices.json; one lock serialises them."""
    client, _root, mod = served
    mod._voices_lock.acquire()
    done = threading.Event()
    result: dict[str, Any] = {}

    def post() -> None:
        result["r"] = client.post("/voices", headers=auth(), json=body())
        done.set()

    t = threading.Thread(target=post)
    t.start()
    assert not done.wait(0.5), "the write ran while voice-seed's lock was held"
    mod._voices_lock.release()
    t.join(10)
    assert done.is_set() and result["r"].status_code == 200


def test_the_slug_is_the_brains(served) -> None:
    """A voice id the brain's `voice_id` builds is one this store accepts."""
    from brain.console.voice import MAX_UPLOAD_BYTES, voice_id

    store = load_voice_store()
    for typed in ("Sam Jones", "  ryan's voice 2 ", "A" * 64):
        assert store.ID_RE.match(voice_id(typed)), typed
    assert store.MAX_AUDIO_BYTES == MAX_UPLOAD_BYTES


# ------------------------------------------- task 119 follow-ups, one window


def test_the_docstring_says_synthesis_DOES_NOT_VALIDATE_THE_VOICE_ID() -> None:
    """**THE FINDING OF THE NIGHT, asserted over the source because behaviour
    cannot see it from here.**

    `/v1/audio/speech` is upstream's route and it does not validate: an unknown
    voice id, and an EMPTY one, render **byte-identically to the default voice**
    with a 200 (results 119, measured on the box: ref_voice, `no_such_voice_xyz`
    and `""` all 103,724 B, sha12 `97da70623d66`). So a failed clone sounds
    exactly like a working robot, and `/voices` plus `GET /v1/models` are the
    only contract for which ids exist.

    This is a weaker guarantee than a driven one and is named as weaker: the
    middleware that could 404 it would have to read request bodies on the 20 ms
    synthesis path, whose failure mode is every request hanging, so the
    validation lands on the brain's side instead (planning's ruling). What this
    test holds is that the file SAYS so, because the next reader of
    `run_server.py` will otherwise assume a 200 means the voice was used.
    """
    src = (REPO / "deploy" / "tts-qwen3-vc" / "run_server.py").read_text("utf-8")
    head = src[:src.index("import ")] if "import " in src else src
    low = head.lower()
    assert "does not validate" in low, "the docstring must say synthesis does not validate"
    assert "default voice" in low, "and that an unknown or empty id renders the default"


def test_the_unit_runs_the_container_as_the_owner_not_as_root() -> None:
    """Task 119 window 2 left the store's writes **root-owned, mode 0600**, so
    the operator who owns the directory could not READ the file the server had
    just written — no sha check, no inspection, no backup, and this box's worker
    has no root. The directory is ryan's, so unlink worked and read did not.

    Asserted on the unit file because that is where the fix lives; the running
    container's ownership is read in the window's step line.
    """
    unit = (REPO / "deploy" / "gx10-2" / "tts-qwen3-vc.service").read_text("utf-8")
    directives = [ln for ln in unit.splitlines() if not ln.lstrip().startswith("#")]
    body = "\n".join(directives)
    assert "--user" in body, "the docker run must set --user so writes are the owner's"


def test_orphans_reports_a_stray_EMBEDDING_and_not_only_a_stray_clip(served) -> None:
    """**EARNED IN WINDOW 2.** `orphans` globbed `*.wav` only, so a leftover
    `speakers/<stem>.pt` that no entry names was invisible to the route — and
    when the probe's own cleanup needed to find one, it had to list the
    directory rather than ask. An instrument that recognises only the litter it
    can name is the `tbody tr` fault in another dress.

    Both kinds are reported, each labelled, because a stray clip and a stray
    embedding want different repairs: a clip with no entry is a replaced voice's
    old audio, an embedding with no entry is a precompute whose voice is gone.
    """
    client, root, _mod = served
    (root / "ghost-deadbeef.wav").write_bytes(clip(0.2, 1))
    (root / "speakers").mkdir(exist_ok=True)
    (root / "speakers" / "ghost-deadbeef.pt").write_bytes(b"not a real tensor")

    out = client.get("/voices", headers=auth()).json()
    assert "ghost-deadbeef.wav" in out["orphans"], out
    assert "ghost-deadbeef.pt" in out.get("orphan_embeddings", []), out
