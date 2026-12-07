"""883: the second listen's swap to Cohere Transcribe 2.0 is prepared, not made.

Brief 883 (personality.md 2.5, the second pass): one land on Ryan's word. 881
measured `CohereLabs/cohere-transcribe-2.0` @ 48365bd7 right 31 to 2 against
the live Parakeet v2 on his turns. This file holds what the swap needs:

- THE CLIENT'S SWITCH. `BRAIN_VOICE_SECOND_PASS_LANGUAGE` (default empty):
  set, the request carries a `language` form field. 710 found the live model
  could not be asked for English (NeMo-Speech.cpp ignores the field); this one
  can, and its card says to ask on clips under 4 s. Empty, the gateway sends
  the bytes it sent before, through the very same `_post`.
- 710's REFUSALS KEPT: a non-Latin answer is refused, and the first listen
  stands on an empty or late second -- with the candidate's id on the row.
- THE UNIT: a new file, not installed; its offline flags asserted, and its
  server (`deploy/gx10-2/cohere-asr/serve.py`) refusing to start without them.

Nothing here opens a socket, loads a model or reads the live store.
"""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import pathlib
import re
import time
import urllib.request

from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig

ROOT = pathlib.Path(__file__).resolve().parents[2]
UNIT = ROOT / "deploy" / "gx10-2" / "stt-second-pass-cohere.service"
SERVE = ROOT / "deploy" / "gx10-2" / "cohere-asr" / "serve.py"
SESSION_PY = ROOT / "brain" / "src" / "brain" / "gateway_voice" / "session.py"
URL = "http://192.168.88.3:18807/v1/audio/transcriptions"
CANDIDATE = "cohere-transcribe-2.0"
REVISION = "48365bd792a8542f8a833ee468c261106a9dc80d"
PCM = b"\x01\x00" * 16000


def _run(coro):
    return asyncio.run(coro)


def _capture(fn, *args):
    """`fn(*args)` against a fake `urlopen`; the request it built."""
    got = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"text": "ok"}'

    def fake(req, timeout=None):
        got["req"] = req
        return _Resp()

    real = urllib.request.urlopen
    urllib.request.urlopen = fake
    try:
        assert fn(*args) == "ok"
    finally:
        urllib.request.urlopen = real
    return got["req"]


def _serve():
    spec = importlib.util.spec_from_file_location("hexapod_cohere_serve", SERVE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# -- the switch ---------------------------------------------------------------

def test_the_switch_is_set_to_the_candidate_by_default():
    """DECISION 376 (Ryan, "ok let's do the swap"): 883 is the landing, so the
    gateway's defaults ARE the candidate: its one address and port (the unit's),
    its id, and English asked for."""
    for cfg in (VoiceConfig(), VoiceConfig.from_env({})):
        assert cfg.second_pass_url == URL == sp.CANDIDATE_URL
        assert cfg.second_pass_model == CANDIDATE == sp.CANDIDATE_MODEL
        assert cfg.second_pass_language == "en" == sp.CANDIDATE_LANGUAGE
    #: the unit serves on the port the default dials, on the bind address
    assert "-e COHERE_PORT=18807" in _unit() and ":18807/" in URL
    assert "192.168.88.3" in URL
    #: the way back is Parakeet's literal, kept
    assert sp.MODEL == "parakeet-tdt"


def test_the_switch_off_is_the_same_post():
    #: an EMPTY setting turns the field off: the same function, the same bytes
    assert VoiceConfig.from_env(
        {"BRAIN_VOICE_SECOND_PASS_LANGUAGE": ""}).second_pass_language == ""
    assert sp.post_for("") is sp._post
    assert sp.post_for("  ") is sp._post
    assert sp.post_for(None) is sp._post


def test_the_switch_is_read_from_the_brain_env():
    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS_LANGUAGE": " en "})
    assert cfg.second_pass_language == "en"


def test_switched_on_the_request_asks_for_english():
    post = sp.post_for("en")
    import inspect
    #: the closure keeps production's five required parameters (task 285's pin)
    assert list(inspect.signature(post).parameters) == [
        "url", "pcm", "key", "timeout_s", "model"]
    req = _capture(post, URL, PCM, "k", 1.0, CANDIDATE)
    body = req.data
    assert (b'Content-Disposition: form-data; name="language"\r\n\r\nen\r\n') in body
    assert (b'Content-Disposition: form-data; name="model"\r\n\r\n'
            + CANDIDATE.encode() + b'\r\n') in body
    assert b'name="file"; filename="utterance.wav"' in body
    assert req.get_header("Authorization") == "Bearer k"


def test_off_the_body_carries_no_language_field():
    req = _capture(sp._post, URL, PCM, "k", 1.0, CANDIDATE)
    assert b'name="language"' not in req.data


def test_both_second_listen_calls_in_the_session_pass_the_switch():
    """The commit's and the speculative start's calls both send through it."""
    tree = ast.parse(SESSION_PY.read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and ast.unparse(n.func) == "second_pass.transcribe"]
    assert len(calls) == 2
    for c in calls:
        kw = {k.arg: ast.unparse(k.value) for k in c.keywords}
        assert kw.get("post") == "second_pass.post_for(self.config.second_pass_language)"


# -- 710's refusals, on the candidate ---------------------------------------

def test_a_clip_the_candidate_returns_empty_leaves_the_first_pass_standing():
    """881: Cohere was empty on 20 of the 156 clips the 10 s no-onset bound cut."""
    def post(url, pcm, key, timeout_s, model):
        return ""

    r = _run(sp.transcribe(PCM, "I guess I could try them.", url=URL,
                           model=CANDIDATE, post=post))
    assert r.text == "I guess I could try them."
    assert r.source == sp.SOURCE_ERROR and not r.used_second_pass
    assert r.second_text == "" and r.model == CANDIDATE


def test_a_reply_later_than_the_deadline_is_not_waited_for():
    def post(url, pcm, key, timeout_s, model):
        time.sleep(1.0)
        return "far too late"

    async def turn():
        #: timed INSIDE the loop: `asyncio.run` itself joins the abandoned
        #: worker thread at shutdown, which is not the turn waiting
        t0 = time.monotonic()
        r = await sp.transcribe(PCM, "Hey, robot.", url=URL, model=CANDIDATE,
                                deadline_ms=sp.DEADLINE_MS, post=post)
        return r, time.monotonic() - t0

    r, waited = _run(turn())
    assert r.source == sp.SOURCE_TIMEOUT and r.text == "Hey, robot."
    assert r.second_text is None and r.model == CANDIDATE
    #: the turn went on at the deadline, not at the reply
    assert waited < sp.DEADLINE_MS / 1000.0 + 0.35, waited


def test_a_non_latin_answer_from_the_candidate_is_still_refused():
    def post(url, pcm, key, timeout_s, model):
        return "Вичи, катесию."

    r = _run(sp.transcribe(PCM, "Reachy, good to see you.", url=URL,
                           model=CANDIDATE, post=post))
    assert r.source == sp.SOURCE_NOT_LATIN and r.refused_script
    assert r.text == "Reachy, good to see you."


# -- the unit and its server --------------------------------------------------

def _unit() -> str:
    return UNIT.read_text()


def test_the_unit_sets_every_offline_flag():
    text = _unit()
    for flag in ("HF_HUB_OFFLINE=1", "TRANSFORMERS_OFFLINE=1",
                 "HF_HUB_DISABLE_TELEMETRY=1", "DO_NOT_TRACK=1",
                 "USE_HUB_KERNELS=NO"):
        assert f"-e {flag}" in text, flag


def test_the_unit_binds_the_consumer_s_one_address_and_keeps_the_key_off_argv():
    #: the unit's settings, not its header's prose
    text = "\n".join(line for line in _unit().splitlines()
                     if not line.lstrip().startswith("#"))
    assert "-e COHERE_HOST=${HEXAPOD_BIND_ADDR}" in text
    assert "0.0.0.0" not in text and "127.0.0.1" not in text
    #: forwarded bare by docker; a `$STT_API_KEY` systemd expands would be argv
    assert re.search(r"-e STT_API_KEY(\s|\\)", text)
    assert not re.search(r"(?<!\$)\$STT_API_KEY|\$\{STT_API_KEY\}", text)
    assert "Restart=always" in text and "Requires=" not in text


def test_the_unit_pins_the_weights_and_mounts_them_read_only():
    text = _unit()
    assert REVISION in text
    assert re.search(r"-v \S*" + REVISION + r"\S*:/model:ro", text)
    assert "4d3c8dcf" in text  # the transformers overlay 881 measured


def test_the_server_refuses_to_start_without_the_offline_flags_or_a_key():
    serve = _serve()
    ok = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "STT_API_KEY": "k"}
    assert serve.offline_refusal(ok) is None
    for k in ok:
        assert serve.offline_refusal({x: v for x, v in ok.items() if x != k})
    assert serve.offline_refusal(dict(ok, HF_HUB_OFFLINE="0"))


def test_the_server_reads_the_body_the_gateway_sends():
    serve = _serve()
    req = _capture(sp.post_for("en"), URL, PCM, "k", 1.0, CANDIDATE)
    form = serve.parse_multipart(req.data, req.get_header("Content-type"))
    assert form["model"] == CANDIDATE.encode() and form["language"] == b"en"
    assert form["file"] == sp._wav(PCM)
    assert "en" in serve.LANGUAGES
