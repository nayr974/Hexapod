"""302: what admits a two-word phantom, what replaces it, and who gets the label.

**THESE TESTS PIN. THEY DO NOT FIX.** Brief 302 is a code reading taken beside
gx10-1's row reading (301), and the fix brief joins the two. Every assertion
here records what the gateway does TODAY -- including the three things it does
that let a "thank you" nobody said become a turn at 18:40:25.984Z and Ryan's
real words two seconds later carry `speaker_1`. An assertion that reads like a
complaint is still a pin: when the fix lands, the test that fails names the
behaviour that changed, which is the before-picture the fix brief needs.

The three readings, one section each:

1. **Which gate admits a two-word final with music on.** None of them, and the
   enumeration is the point: `bench/302/enumerate_gates.py` walks the AST for
   the six-member barge table, the eight turn-end paths and the five
   `Ruling(True, ...)` drops in `brain/turn/gates.py`, and this section pins
   the three predicates that actually stand between a final and a `chat.send`.
2. **The second pass's replacement rule on a short final.** Any non-empty
   answer inside the deadline replaces the streaming text. There is no length
   comparison, in either direction.
3. **How `speaker_N` becomes `you`.** It does not. `you` is the console's
   fallback for a user row whose `speaker` is NULL, applied by one expression
   in `console/index.html`; the raw diarizer tag renders as itself.

Nothing here opens a socket, calls a model, reads the store or needs the GPU.
"""

from __future__ import annotations

import ast
import asyncio
import re
from pathlib import Path

import pytest
from brain.gateway_voice import diarization as diar
from brain.gateway_voice import gates as gw
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice import turn_end as te
from brain.gateway_voice.playback import PlaybackWindow
from brain.gateway_voice.session import has_speech
from brain.social import addressing as addr
from brain.social import rows as srows
from brain.turn.gates import floor_score

REPO_ROOT = Path(__file__).resolve().parents[2]
SESSION_PY = REPO_ROOT / "brain/src/brain/gateway_voice/session.py"
CONSOLE_HTML = REPO_ROOT / "console/index.html"
ENGINE_PY = REPO_ROOT / "brain/src/brain/turn/engine.py"

#: His 18:40:25.984Z phantom, verbatim. Two words, and also something he says.
PHANTOM = "thank you"


def _fn(path: Path, name: str, cls: str | None = None) -> ast.FunctionDef:
    """The named function's AST node, by SYMBOL and never by line number.

    The gateway is under concurrent edit (CLAUDE.md: a citation into such a
    file is by symbol), and a test that located a clause by line would pin the
    line and not the behaviour.
    """
    tree = ast.parse(path.read_text(), filename=str(path))
    scopes = [tree]
    if cls is not None:
        scopes = [n for n in ast.walk(tree)
                  if isinstance(n, ast.ClassDef) and n.name == cls]
        assert len(scopes) == 1, f"{cls} is not unique in {path.name}"
    found = [n for scope in scopes for n in ast.walk(scope)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name == name]
    assert len(found) == 1, f"{name} is not unique in {path.name}: {len(found)}"
    return found[0]


# =========================================================================
# 1. WHICH GATE ADMITS A TWO-WORD FINAL WITH THE ROBOT SILENT AND MUSIC ON
# =========================================================================


def _silent_room(text: str, *, speech_run_s: float = 0.0) -> gw.BargeInput:
    """The 18:40:25Z shape: no playback frame, nothing sent, a FINAL in hand.

    `PlaybackWindow()` -- the empty one -- is the module's own honest reading
    for a session with no frame, and `gateway_sending=False` with no stop
    stamp is the robot having said nothing. Music on the room speaker reaches
    this object through NO FIELD AT ALL, which is the first half of the
    answer: `BargeInput` has no room-audio input to carry it.
    """
    return gw.BargeInput(
        playback=PlaybackWindow(),
        gateway_sending=False,
        sending_stopped_s=None,
        heard_text=text,
        heard_is_final=True,
        speech_run_s=speech_run_s,
    )


def test_the_barge_table_never_judges_a_final_with_the_robot_silent():
    """Gate 1 of 6 suppresses, so gates 2-6 decide nothing -- and no gate
    REJECTS the final either: `decide_barge` answers a barge question only.

    The enumeration: `BARGE_GATES` is a module-level tuple and this reads it,
    so a seventh gate cannot be added without this count moving.
    """
    assert [g.name for g in gw.BARGE_GATES] == [
        "audible", "echo", "trust_words", "speech_run", "cooldown", "name_gate",
    ]
    verdict = gw.decide_barge(_silent_room(PHANTOM))
    assert verdict.fire is False
    assert verdict.suppressed_by == gw.REASON_NOT_AUDIBLE
    assert verdict.reason == gw.REASON_NOT_AUDIBLE
    #: THE FIRST VOTE DECIDES AND THE REST ARE ADVISORY. `trust_words` is the
    #: gate whose name suggests it holds a two-word utterance back; it votes
    #: False here, because a FINAL is explicitly exempt from it.
    votes = {v.gate: v for v in verdict.votes}
    assert votes["trust_words"].suppress is False
    assert "no partial to distrust" in votes["trust_words"].detail


def test_two_words_is_below_the_echo_check_s_own_floor():
    """`ECHO_MIN_WORDS` is 3, so a two-word final is never even echo-testable.

    This is the gate the brief names first, and it reads the OTHER way from
    how it sounds: it is a floor on SUPPRESSION, not on admission. A two-word
    final cannot be called an echo of the robot, which with music playing is
    exactly the final that should be doubted most.

    BRIEF 389 (2026-11-07) changed the second half: the 3-word floor still
    holds the TEXT vote, but a one- or two-word final whose words are in what
    the robot spoke in the last 5 s is now `short_echo` (388's named risk: such
    an echo committed as a turn barged the robot). Below the floor and not in
    its recent words, it is still not an echo.
    """
    assert gw.ECHO_MIN_WORDS == 3
    assert len(PHANTOM.split()) == 2
    echoing = gw.BargeInput(
        playback=PlaybackWindow(),
        heard_text=PHANTOM,
        heard_is_final=True,
        tts_text=f"Well, {PHANTOM}!",
        tts_text_age_s=0.5,
    )
    assert echoing.words < gw.ECHO_MIN_WORDS
    verdict = gw.echo_check(echoing)
    assert verdict.reason == gw.REASON_ECHO_SHORT, "389: its own recent words"
    assert verdict.matched_from == gw.SHORT_ECHO_FROM_RECENT
    import dataclasses

    elsewhere = dataclasses.replace(echoing, tts_text="Something else entirely.")
    assert gw.echo_check(elsewhere).is_echo is False


def test_the_min_turn_guard_is_the_only_energy_question_and_eou_skips_it():
    """`complete()` is the ONE clause in the turn-end path that reads how much
    speech the VAD heard -- and an engine EOU overrides it on any length.

    `bench/302/enumerate_gates.py` prints the eight finalize paths; of them
    only `_on_pause` consults `complete`, and `_commit_on_eou` routes into
    `_on_pause` with `engine_eou=True`, which returns complete unconditionally.
    """
    assert te.VAD_MIN_TURN_S == 0.45
    #: Below the guard with no EOU: not complete, so the fallback arms.
    assert te.complete(0.20, False) == (False, 0.6)
    #: The same 0.20 s with the engine's EOU: complete, confidence 0.9.
    assert te.complete(0.20, True) == (True, 0.9)
    #: And zero voiced seconds -- an utterance the VAD never opened on at all.
    assert te.complete(0.0, True) == (True, 0.9)


def test_the_partial_stall_path_finalizes_a_turn_the_vad_never_opened():
    """Path 5 asks only "is the latest partial non-empty", never the VAD.

    Driven through the production entry points -- `note_partial` then the
    clock -- and not by assigning the endpointer's state, because a fixture
    that reaches a state by the boundary proves nothing about the path.
    """
    from brain.turn import ManualClock

    clock = ManualClock()
    finals: list[tuple[str, str, bool]] = []
    commits: list[int] = []
    ep = te.TurnEndpointer(
        send_commit=lambda: commits.append(1),
        emit_final=lambda text, reason, rejected: finals.append((text, reason, rejected)),
        clock=clock,
        vad=None,
    )
    #: No `feed_audio`, so `_speech_start_at` is None and `_voiced_span()` is
    #: 0.0: the VAD heard nothing at all behind these two words.
    ep.note_partial(PHANTOM)
    assert ep._voiced_span() == 0.0
    clock.advance(ep.partial_stall_s + 0.01)
    ep.note_engine_final(PHANTOM)
    assert finals == [(PHANTOM, "partial_stall", False)]


def test_the_shipped_filter_rejects_nothing_so_rejected_is_always_false():
    """The `rejected` flag `_emit_final` branches on comes from a filter that
    is OFF by construction, on evidence that would read as a hallucination."""
    evidence = te.TurnEvidence(
        text=PHANTOM, reason="partial_stall", partial_growth=2,
        voiced_s=0.0, partials=1,
    )
    assert te.NoHallucinationFilter().rejects(evidence) is False
    #: And it is the default the endpointer installs when no filter is passed.
    ep = te.TurnEndpointer(send_commit=lambda: None, emit_final=lambda *a: None)
    assert isinstance(ep.filter, te.NoHallucinationFilter)


def test_exactly_three_predicates_stand_between_a_final_and_a_chat_send():
    """The admission clause of `VoiceSession._emit_final`, read from the AST.

    "No gate rejects this" is a claim about the gates enumerated, so the
    enumeration is the assertion: the guard is a three-term `or` over `drive`,
    `rejected` and `has_speech`, and NOTHING in it reads a word count, a VAD
    span, a clip length or the room's audio. A fourth term -- the natural
    shape of the fix -- reds this test and names itself.

    **302 PREDICTED 303 WOULD RED THIS TEST AND IT DID NOT, WHICH IS A
    FINDING.** 303 added no term to this clause: it made the second pass
    return the EMPTY streaming final instead of the engine's invention, so
    the guard that was already here -- `has_speech(text)` -- does the
    refusing, on a string that is now empty. The clause is still three terms
    and this test is still green and still true. A fix that needs no new
    predicate is a smaller fix than one that does, and the before-picture is
    what showed that.
    """
    fn = _fn(SESSION_PY, "_emit_final", cls="VoiceSession")
    guards = [n for n in ast.walk(fn)
              if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp)
              and isinstance(n.test.op, ast.Or)]
    assert len(guards) == 1, "the admission clause is no longer the one BoolOp"
    terms = {ast.unparse(v) for v in guards[0].test.values}
    assert terms == {"not self.drive", "rejected", "not has_speech(text)"}
    #: And the one content test among them is "any alphanumeric character".
    assert has_speech(PHANTOM) is True
    assert has_speech("...") is False


def test_the_brain_side_gates_admit_the_phantom_on_their_own_evidence():
    """The floor gate and the addressing gate, driven with 18:40Z's shape.

    `bench/302/enumerate_gates.py` prints all five `Ruling(True, ...)` drops
    in `brain/turn/gates.py`; the two reachable for a lone present person
    mid-conversation are the floor's AMBIENT and addressing's CLOSED, and
    neither fires here.
    """
    #: THE FLOOR GATE: he is alone in the room, so `solo` short-circuits the
    #: whole score and the classifier is never asked. Word count is not an
    #: input to `floor_score` at all.
    score = floor_score(name_hit=False, n_present=1, n_speakers=1,
                        engagement=0.0, gaze=False, theta0=0.35)
    assert score.solo is True
    assert score.name_hit is False

    #: THE ADDRESSING GATE: he had been talking since 18:12Z, so the state is
    #: OPEN and clause 4 admits -- on the state, never on the utterance.
    state = addr.Addressing(state=srows.ADDRESSING_OPEN, who="id:Ryan", since=1.0)
    step = addr.step_voice(state, text=PHANTOM, speaker="speaker_1",
                           names=("reachy",), now=100.0)
    assert step.admit is True
    assert step.why == srows.ADDRESSING_WHY_OPEN
    #: The same two words against a CLOSED state are overheard, which is the
    #: control: the clause that decides is the STATE and not the text.
    closed = addr.step_voice(addr.Addressing(), text=PHANTOM, speaker="speaker_1",
                             names=("reachy",), now=100.0)
    assert closed.admit is False


# =========================================================================
# 2. THE SECOND PASS'S REPLACEMENT RULE ON A SHORT FINAL
# =========================================================================


def _run(coro):
    return asyncio.run(coro)


def test_any_non_empty_answer_replaces_the_streaming_text_however_long():
    """THE REPLACEMENT RULE, AS CODE: non-empty inside the deadline wins.

    Both directions are pinned in one test because the rule has no direction:
    a second pass that returns four times the streaming text replaces it, and
    so does one that returns a third of it. Nothing compares the two lengths.
    BRIEF 746 (3) flips the second half: fewer than half the words keeps
    the first pass.
    """
    longer = "Thank you. So what I was going to say about the album is this."

    def post_longer(url, pcm, key, timeout, model):
        return longer

    res = _run(sp.transcribe(b"\x00\x00" * 8000, PHANTOM, url="http://x",
                             post=post_longer))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.text == longer
    assert res.streaming_chars == len(PHANTOM)
    assert res.second_pass_chars == len(longer)
    assert res.differs is True
    assert res.used_second_pass is True

    def post_shorter(url, pcm, key, timeout, model):
        return "Hm."

    short = _run(sp.transcribe(b"\x00\x00" * 8000, longer, url="http://x",
                               post=post_shorter))
    assert short.source == sp.SOURCE_SECOND_PASS
    #: FLIPPED BY BRIEF 746 (3): an answer with fewer than half the first
    #: pass's words no longer replaces it (12-02T16:12:57Z: 98 characters of
    #: his words replaced by 5). The first pass stands and the rule says so.
    assert short.text == longer and short.rule == sp.RULE_SHORT


def test_the_only_rejection_is_an_empty_transcript():
    """The one content test in `transcribe`, and it is `.strip()`."""
    for answer in ("", "   ", "\n\t"):
        res = _run(sp.transcribe(b"\x00\x00" * 8000, PHANTOM, url="http://x",
                                 post=lambda *a, _a=answer, **k: _a))
        assert res.source == sp.SOURCE_ERROR
        assert res.text == PHANTOM
        assert res.second_pass_chars == 0


def test_transcribe_never_compares_the_two_char_counts():
    """Read from the AST, because an absence is what is being claimed.

    **FLIPPED BY 303.** This pinned that `n_stream` was read FIVE times and
    every one of them was an argument to a constructor: the streaming
    length went on the row and nothing read it. 303 made it a predicate --
    `n_stream == 0` is half of the refusal -- so the count moved to seven
    and the "only recorded" half of the pin is gone, deliberately.

    **The other half stands and still matters.** `streaming_chars` and
    `second_pass_chars` are still never weighed against each other: the
    second pass still adopts an answer four times longer as readily as one a
    third as long, and 303 did not change that. The refusal is about whether
    the streaming pass heard ANYTHING, not about which answer is better.
    """
    fn = _fn(REPO_ROOT / "brain/src/brain/gateway_voice/second_pass.py", "transcribe")
    for cmp_node in (n for n in ast.walk(fn) if isinstance(n, ast.Compare)):
        rendered = ast.unparse(cmp_node)
        assert not ("n_stream" in rendered and "text" in rendered), rendered
    uses = [n for n in ast.walk(fn)
            if isinstance(n, ast.Name) and n.id == "n_stream" and isinstance(n.ctx, ast.Load)]
    #: BRIEF 710 adds an eighth, the script refusal's result -- an argument.
    assert len(uses) == 8, f"n_stream is read {len(uses)} times, not 8"
    #: AND EXACTLY ONE OF THEM IS A TEST. 303's branch is the only place the
    #: streaming length decides anything; the other six are still arguments.
    compares = [ast.unparse(n) for n in ast.walk(fn)
                if isinstance(n, ast.Compare) and "n_stream" in ast.unparse(n)]
    assert compares == ["n_stream == 0"], compares


def test_a_phantom_final_and_a_real_short_reply_leave_identical_evidence():
    """"Thank you" is also something he says, and the result cannot tell them
    apart: same streaming text, same engine answer, same every field.

    This is the pin the fix brief needs most. Whatever distinguishes a final
    the streaming pass produced from music from one he actually spoke, it is
    not in `SecondPassResult` today.
    """
    def post(url, pcm, key, timeout, model):
        return "Thank you."

    fields = ("source", "text", "streaming_chars", "second_pass_chars",
              "differs", "http_status", "model")

    #: FLIPPED BY 303 IN THE ONE CASE THAT MATTERS. WITH STREAMING TEXT the
    #: two are still byte-identical whatever the clip was, because the second
    #: pass still never weighs its answer against the streaming one.
    from_music = _run(sp.transcribe(b"\x11\x22" * 8000, PHANTOM, url="http://x",
                                    post=post, peak_prob=0.0018))
    from_ryan = _run(sp.transcribe(b"\x33\x44" * 8000, PHANTOM, url="http://x",
                                   post=post, peak_prob=0.9972))
    assert ({f: getattr(from_music, f) for f in fields}
            == {f: getattr(from_ryan, f) for f in fields})

    #: WITH NO STREAMING TEXT -- the 18:40:25Z shape, which is the one the
    #: phantom was actually in -- the clip's own VAD peak now separates them,
    #: and `reason` says which was which.
    silent = _run(sp.transcribe(b"\x11\x22" * 8000, "", url="http://x",
                                post=post, peak_prob=0.0018))
    spoken = _run(sp.transcribe(b"\x33\x44" * 8000, "", url="http://x",
                                post=post, peak_prob=0.9972))
    assert silent.source == sp.SOURCE_NO_SPEECH
    assert silent.reason == sp.REASON_NO_SPEECH
    assert spoken.source == sp.SOURCE_SECOND_PASS
    assert spoken.reason is None


def test_without_an_onset_the_clip_is_everything_since_the_previous_final():
    """297's left bound is the VAD's `speech_start`, and NOTHING ELSE SETS IT.

    `take` resets the buffer at every final, so the right bound always holds.
    The left bound holds only when `mark_onset` ran -- so on a turn whose
    audio the VAD never opened on, the pre-297 clip stands in full, with
    `lead_s` 0.0 on the row saying so.
    """
    buf = sp.UtteranceBuffer()
    buf.add(b"\x00\x00" * (sp.SAMPLE_RATE * 4))   # four seconds of room
    buf.add(b"\x01\x01" * (sp.SAMPLE_RATE * 1))   # one second of "speech"
    assert buf.seconds == pytest.approx(5.0)
    assert buf.lead_s == 0.0
    #: FLIPPED BY 303 FOR THE MEASURED CASE. `mark_onset` is still the only
    #: thing that trims and `take` alone is still unchanged -- but the
    #: production path no longer calls `take` alone: `_maybe_second_pass`
    #: calls `seal` first, and `seal` bounds a clip the VAD RAN over and
    #: never opened at `MAX_NO_ONSET_CLIP_S`. NO VAD FRAME WAS SCORED here,
    #: so there is no onset to be absent: the clip is unclassified, nothing
    #: is trimmed, and the pre-297 behaviour stands in full. That case 303
    #: deliberately left alone; its own file drives the other two bounds.
    assert buf.seal() == sp.BOUND_UNCLASSIFIED
    clip = buf.take()
    assert len(clip) == 5 * 2 * sp.SAMPLE_RATE, "the whole buffer, head and all"
    #: And the reset is real: the next clip starts empty whatever happened.
    assert buf.seconds == 0.0
    assert buf.take() == b""

    #: With an onset, the head goes bar the pre-roll -- the 297 behaviour,
    #: pinned here as the control for the branch above.
    buf2 = sp.UtteranceBuffer()
    buf2.add(b"\x00\x00" * (sp.SAMPLE_RATE * 4))
    buf2.add(b"\x01\x01" * (sp.SAMPLE_RATE * 1))
    buf2.mark_onset()
    assert buf2.lead_s == pytest.approx(5.0 - sp.ONSET_PRE_ROLL_S)
    assert buf2.seconds == pytest.approx(sp.ONSET_PRE_ROLL_S)


def test_the_buffer_is_taken_before_the_flag_is_consulted():
    """`_maybe_second_pass` reads and takes the clip above its own `if`.

    Pinned from the AST because it is an ORDER and not a value: with the
    take below the flag, a brain that turned the second pass off mid-session
    would hand the next enabled turn an hour of audio.
    """
    fn = _fn(SESSION_PY, "_maybe_second_pass", cls="VoiceSession")
    take_at = [i for i, stmt in enumerate(fn.body)
               if "self._second_pass_audio.take()" in ast.unparse(stmt)]
    flag_at = [i for i, stmt in enumerate(fn.body)
               if isinstance(stmt, ast.If) and "self.config.second_pass" in ast.unparse(stmt.test)]
    assert len(take_at) == 1 and len(flag_at) == 1
    assert take_at[0] < flag_at[0]


# =========================================================================
# 3. HOW `speaker_N` BECOMES `you` -- AND THAT IT DOES NOT
# =========================================================================


def _word(speaker: str | None, start: float, end: float) -> diar.SpeakerWord:
    return diar.SpeakerWord(word="w", speaker=speaker, start=start, end=end)


def test_the_console_has_exactly_one_user_label_chooser_and_it_is_a_fallback():
    """`you` is what a user row renders when `speaker` is NULL. That is all.

    **FLIPPED BY 303, IN BOTH ASSERTIONS.** This pinned two facts that were
    one defect: the fallback for an empty `speaker` was `"you"`, and the
    resolved name was not read here at all. 303 changed both -- the fallback
    is `"untagged"` and `speaker_label` is read first -- so what is pinned
    now is that there is still exactly ONE chooser and it still falls back
    rather than guessing.

    `you` itself is pinned in 303's own file
    (`test_the_console_chooser_reads_the_binding_and_reserves_you_for_web`):
    it survives, on `source === "web"`, which is the only place it was ever
    true.

    The expression is JavaScript, so it is pinned as source. Comments are
    stripped first: the default is DISCUSSED in a comment above the line
    that applies it, and a bare search finds two sites and reports the wrong
    denominator.
    """
    code = "\n".join(re.sub(r"//.*$", "", line)
                     for line in CONSOLE_HTML.read_text().splitlines())
    sites = re.findall(r'row\.speaker\s*\|\|\s*"[^"]*"', code)
    assert sites == ['row.speaker || "untagged"'], sites
    #: The branch above it is the robot's own sources, by `turns.source`. BRIEF 535 adds `timer`.
    robot_sources = ('const ROBOT_SOURCES = ["social", "presence", '
                     '"iv_proposal", "iv_proposal_deliver", "inner_life", "timer"];')
    assert robot_sources in code
    #: AND THE RESOLVED NAME IS READ FIRST NOW. The same slice of source that
    #: carried `assert "label" not in chooser` carries the opposite: the
    #: binding the brain resolved reaches the screen.
    chooser = code[code.index("userLabel(row) {"):][:300]
    assert "row.speaker_label" in chooser


def test_a_turn_with_no_tagged_words_carries_no_speaker_and_so_renders_you():
    """The phantom's half: untagged -> `frame_fields` is empty -> NULL -> `you`.

    All four fields or none (the contract's `dependentRequired`), so there is
    no shape in which a turn carries an epoch without a speaker.
    """
    none_tagged = diar.reduce_words([_word(None, 0.0, 0.4), _word(None, 0.5, 0.9)])
    assert none_tagged.tagged is False
    assert none_tagged.speaker is None
    assert diar.frame_fields(none_tagged, "f3484d44") == {}
    #: And with tags but no epoch -- a socket that minted none -- also empty.
    tagged = diar.reduce_words([_word("speaker_1", 0.0, 0.4)])
    assert diar.frame_fields(tagged, None) == {}


def test_his_real_words_carry_the_raw_tag_and_so_render_as_speaker_1():
    """The other half, and it needs no phantom before it.

    `speaker_1` on his turn is not a label stolen by an earlier utterance: it
    is the diarizer's own positional id, passed through to `turns.speaker`
    unchanged. The id is whatever the engine emitted for that commit, and
    `diarization.py`'s own header records that the numbering is not reliable
    across utterance boundaries in either direction.
    """
    tagged = diar.reduce_words([_word("speaker_1", 1.0, 1.4), _word("speaker_1", 1.5, 1.9)])
    assert tagged.speaker == "speaker_1"
    assert tagged.split is False
    fields = diar.frame_fields(tagged, "f3484d44")
    assert fields["speaker"] == "speaker_1"
    assert fields["speaker_epoch"] == "f3484d44"
    #: A CONTESTED turn binds nobody and therefore renders `you` as well --
    #: the same console fallback, reached by a different road.
    split = diar.reduce_words([_word("speaker_1", 0.0, 0.4), _word("speaker_2", 0.5, 0.9)])
    assert split.split is True
    assert split.speaker is None
    assert diar.frame_fields(split, "f3484d44")["speaker"] is None


def test_the_epoch_is_minted_per_socket_and_binding_needs_the_turn_too():
    """`<speaker_epoch>:<turn_seq>:<speaker_N>`: a binding is about ONE turn.

    So a phantom cannot steal a binding from the turn after it even in
    principle -- the key carries the turn sequence, and a key short of it is
    refused. Nothing about the FIRST turn of an epoch is privileged.
    """
    from brain.turn import binder

    key = binder.binding_key("speaker_1", "f3484d44", 3633)
    assert key == "f3484d44:3633:speaker_1"
    assert binder.binding_key("speaker_1", "f3484d44", None) is None
    assert binder.binding_key("speaker_1", "", 3633) is None
    assert binder.speaker_of_key(key) == "speaker_1"
    assert binder.turn_seq_of_key(key) == 3633


def test_bind_speaker_writes_the_binding_row_and_never_the_turn_s_column():
    """Its docstring says so; this reads the body and agrees with it.

    If `bind_speaker` wrote `turns.speaker`, the console's raw render would
    be a resolved name and the label question would have a different answer.
    It writes exactly one collection, and that collection is not `turns`.
    """
    fn = _fn(ENGINE_PY, "bind_speaker", cls="RunEngine")
    written = {ast.literal_eval(call.args[0])
               for call in ast.walk(fn)
               if isinstance(call, ast.Call)
               and isinstance(call.func, ast.Attribute)
               and call.func.attr in ("set", "append")
               and call.args and isinstance(call.args[0], ast.Constant)
               and isinstance(call.args[0].value, str)}
    assert written == {"speaker_bindings"}, written


# =========================================================================
# 4. 301's CAUSE, FOLDED IN AND PINNED, NOT FIXED
#
# gx10-1 landed 301 (origin ccb054e09) while this reading was being taken:
# the 18:40:25Z clip was 2.944 s of SILENCE -- `streaming_chars` 0, an empty
# partial, a VAD peak of 0.0018 against a 0.5 threshold -- and Granite wrote
# "thank you" into it 113 ms after an unmute. 297 DID fire (16 rows, 11 with
# `lead_s` > 0), so the reset runs and clip length was never the whole cause.
# These pin the two things that reading asks of the source: that nothing on
# the second-pass path tests for speech being present, with the enumeration
# that claim rests on, and that the onset trim has exactly one production
# caller and is therefore inert on a turn the VAD never opened.
# =========================================================================

SECOND_PASS_PY = REPO_ROOT / "brain/src/brain/gateway_voice/second_pass.py"

#: Every name the gateway has for "the microphone heard speech energy". The
#: pin below asserts that no conditional on the second-pass path mentions one.
#: `has_speech` is in the list and is NOT one of them -- it counts alphanumeric
#: characters in a STRING -- which is itself the finding: the only predicate
#: in the path named for speech is a predicate about text.
ENERGY_NAMES = (
    "speech_run_s", "voiced_s", "_voiced_span", "_speech_start_at", "vad",
    "speech_start", "peak", "rms", "energy", "silence_s", "has_speech",
    "min_turn_s", "audible",
)


def _tests_in(fn: ast.AST) -> list[str]:
    """Every branch condition in a function, unparsed. The DENOMINATOR."""
    out: list[str] = []
    for node in ast.walk(fn):
        if isinstance(node, (ast.If, ast.IfExp, ast.While)):
            out.append(ast.unparse(node.test))
        elif isinstance(node, ast.Assert):
            out.append(ast.unparse(node.test))
    return out


def test_nothing_on_the_second_pass_path_asks_whether_there_was_speech():
    """HOW THIS WAS ENUMERATED, because the claim is an absence.

    The path is three functions -- `VoiceSession._maybe_second_pass`, which
    takes the clip and calls; `second_pass.transcribe`, which decides whether
    the answer is used; and `second_pass._post`, which sends it. Every branch
    condition in all three is collected from the AST and printed into the
    assertion, so the denominator is in the failure message and a new branch
    cannot slip past by being somewhere this test did not look.

    **FLIPPED BY 303, AND THIS IS THE CENTRAL FUSE OF THE WHOLE FILE.** It
    pinned SEVEN conditions of which NONE named a speech quantity, with the
    energy names asserted absent one by one. 303 adds three and two of them
    are speech questions: the refusal itself, and the observability test in
    front of it. The denominator is still in the failure message and a new
    branch still cannot slip past by being somewhere this test did not look.

    What is asserted now is the shape of the answer rather than its absence:
    the path holds exactly TEN conditions (TWELVE since brief 710's script
    refusal, SEVENTEEN since brief 800's lost first listen), exactly one of them weighs the
    VAD's peak against a threshold, and exactly one asks whether that peak
    was ever measured -- the third state, which a two-case fix gets wrong.
    """
    maybe = _fn(SESSION_PY, "_maybe_second_pass", cls="VoiceSession")
    transcribe = _fn(SECOND_PASS_PY, "transcribe")
    #: BRIEF 883: `_post` now hands its body to `_send` (the request with an
    #: optional `language` field), so the sender's conditions are read there.
    post = _fn(SECOND_PASS_PY, "_send")
    conditions = _tests_in(maybe) + _tests_in(transcribe) + _tests_in(post)
    assert conditions == [
        "not self.config.second_pass",
        "result.committed_nothing",
        #: BRIEF 710: the script refusal's counter, and the refusal itself
        #: below -- a question about the answer's letters, not about speech.
        "result.refused_script",
        #: BRIEF 859d (rider): `differs` now compares the two listens, so the
        #: "replaced the final" log line also asks whether the settled text
        #: changed -- a question about the words, not about speech.
        "result.used_second_pass and result.differs and (result.text != text)",
        #: BRIEF 800: the first listen was lost -- its log line, then its
        #: settle onto the row; a fact about the socket, not about speech.
        "first_lost",
        "peak_prob is None",
        #: BRIEF 746: the first partial's offset onto the row -- a time, not
        #: a measure of speech.
        "first_partial_s is None",
        "first_lost",
        "not pcm",
        "n_stream == 0 and peak_prob is not None "
        "and (float(peak_prob) < float(vad_threshold))",
        #: BRIEF 800: the lost turn's longer deadline, and below its settle.
        "first_lost",
        "not (text or '').strip()",
        "non_latin_letters(text)",
        "first_lost",
        "status",
        "status",
        #: BRIEF 883: the switch's form field -- a question about the
        #: request, not about speech.
        "language",
        "key",
    ], conditions
    #: ONE condition weighs speech energy, and it is the refusal.
    weighs = [c for c in conditions if "vad_threshold" in c]
    assert len(weighs) == 1, weighs
    #: ONE asks whether the quantity was observable at all, and it guards the
    #: field that carries it onto the row -- `None` is not `0.0`.
    assert "peak_prob is None" in conditions
    #: AND THE SIX THAT WERE THERE BEFORE STILL NAME NO SPEECH QUANTITY.
    for condition in conditions:
        if "peak_prob" in condition:
            continue
        for name in ENERGY_NAMES:
            assert name not in condition, f"{name!r} now appears in {condition!r}"


def test_a_silent_clip_and_an_empty_streaming_final_still_become_a_turn():
    """301's shape, driven end to end through `transcribe`.

    `streaming_chars` 0 is not a refusal: the clip is sent, the engine's
    invention is non-empty, so it is adopted whole, and the text that comes
    back out has alphanumeric characters in it and therefore passes
    `has_speech` -- the gateway's last content test -- on its way to a
    `chat.send`.
    """
    silence = b"\x00\x00" * int(2.944 * sp.SAMPLE_RATE)
    assert len(silence) == 94208

    def granite(url, pcm, key, timeout, model):
        return "Thank you."

    #: FLIPPED BY 303, AND THE FLIP IS A CHANGE OF SUBJECT, NOT OF VERDICT.
    #: This call passes no `peak_prob`, so it is now the UNMEASURED case: a
    #: build whose VAD scored no frame over the clip, where this process
    #: cannot say there was no speech and the request goes out exactly as it
    #: did before. It still commits and the test name is still accurate --
    #: but it no longer describes production, where the VAD runs.
    res = _run(sp.transcribe(silence, "", url="http://x", post=granite))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.streaming_chars == 0
    assert res.text == "Thank you."
    assert res.differs is True
    #: And the text the gateway now holds is a turn by the only test left.
    assert has_speech(res.text) is True

    #: THE MEASURED CLIP -- the 18:40:25Z row's own VAD peak against its own
    #: threshold, same bytes, same engine, same empty streaming final. This
    #: is the arm production takes, and it commits nothing. The pre-fix
    #: module is driven on the same fixture in
    #: `bench/303/prefix_reproduction.py`.
    measured = _run(sp.transcribe(silence, "", url="http://x", post=granite,
                                  peak_prob=0.0018, vad_threshold=0.5))
    assert measured.source == sp.SOURCE_NO_SPEECH
    assert measured.reason == sp.REASON_NO_SPEECH
    assert measured.text == ""
    assert has_speech(measured.text) is False


def test_the_second_pass_runs_before_the_has_speech_guard_not_after():
    """The ORDER, from the AST, because it is why an empty final can speak.

    `_emit_final` replaces `text` with the second pass's answer and THEN asks
    `has_speech(text)`. A streaming final of zero characters would not have
    survived that guard; the answer written over it does.
    """
    fn = _fn(SESSION_PY, "_emit_final", cls="VoiceSession")
    body = [ast.unparse(stmt) for stmt in ast.walk(fn)]
    replace_at = next(i for i, s in enumerate(body)
                      if s == "text = await self._maybe_second_pass(text)")
    guard_at = next(i for i, s in enumerate(body)
                    if s.startswith("if not self.drive or rejected"))
    assert replace_at < guard_at


def test_mark_onset_has_exactly_one_production_call_site():
    """Walked, not grepped: a brief said two writers this week and a walk
    found six.

    Every `.py` under the four src dirs and `tools/` is parsed and every
    Call and attribute Load named `mark_onset` collected. One site, in
    `VoiceSession.on_binary`, under `speech_start` -- so a turn whose audio
    the VAD never opened on is never marked, the trim never runs, `lead_s`
    stays 0.0 and the clip is everything since the previous final. That is
    the 60 s cap with `lead_s` 0.0 and `truncated` 1 that gx10-1 found twice
    tonight, and it is a PROPERTY OF THE WIRING and not of 297's code.
    """
    roots = [REPO_ROOT / d for d in
             ("brain/src", "perception/src", "mind/src", "body/src", "tools")]
    #: DEDUPED ON POSITION. `self.buf.mark_onset()` is BOTH a `Call` and an
    #: `Attribute` in one walk, so a naive count reads two sites for one line
    #: -- the same shape of error as the grep this walk replaces, arrived at
    #: from the other side.
    sites: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.py")):
            try:
                tree = ast.parse(path.read_text(), filename=str(path))
            except SyntaxError:  # pragma: no cover - a tool fixture
                continue
            for node in ast.walk(tree):
                #: An `Attribute` Load covers `x.mark_onset` whether it is
                #: called here or bound and called elsewhere; a bare `Name`
                #: call covers a module-level function of that name.
                named = (
                    (isinstance(node, ast.Attribute)
                     and isinstance(node.ctx, ast.Load)
                     and node.attr == "mark_onset")
                    or (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "mark_onset")
                )
                if named:
                    sites.add(f"{path.relative_to(REPO_ROOT)}:{node.lineno}")
    assert len(sites) == 1, sorted(sites)
    assert next(iter(sites)).startswith(
        "brain/src/brain/gateway_voice/session.py:"), sorted(sites)

    #: And it is reached only from the VAD's own event, under the flag. Every
    #: `If` that CONTAINS the call is collected and sorted by size, so the
    #: whole guard chain is the assertion and not just its innermost link: the
    #: mark happens when the flag is on AND the VAD raised `speech_start`.
    on_binary = _fn(SESSION_PY, "on_binary", cls="VoiceSession")
    chain = sorted(
        (ast.unparse(n) for n in ast.walk(on_binary)
         if isinstance(n, ast.If)
         and "self._second_pass_audio.mark_onset()" in ast.unparse(n)),
        key=len,
    )
    assert len(chain) == 3, chain
    assert chain[0].startswith("if self.config.second_pass:")
    assert "event.kind == 'speech_start'" in chain[-1]


def test_the_clip_buffer_holds_no_measure_of_speech_at_all():
    """`UtteranceBuffer.__slots__` is the whole of what a clip knows itself to be.

    **FLIPPED BY 303.** This pinned five slots and the cost that followed
    from them: "a speech test on this path cannot be written from what the
    buffer carries today". 303 paid that cost -- `_vad_frames`, `peak_prob`
    and `bound` are the three slots it added, fed off `vad.on_frame`, the
    same tap `cut.CutTap.note` already sat on.

    The sentence that is still true and is what this now pins: **the BYTES
    still carry nothing.** A second of digital silence still reads exactly
    as a second of his voice to `seconds`, `lead_s` and `truncated`. The
    measure is beside the audio, taken by the VAD, and never derived from
    the samples -- which is why `peak_prob` can be `None`.
    """
    #: BRIEF 437 added `_walls`: each chunk's arrival on the box's clock,
    #: the turn's start -- a time, still no measure of speech.
    assert sp.UtteranceBuffer.__slots__ == (
        "_chunks", "_walls", "_bytes", "_onset_marked", "lead_s",
        "truncated", "_vad_frames", "peak_prob", "bound",
        #: BRIEF 746: positions and the pre-roll used -- times, still no
        #: measure of speech.
        "_pos0", "_partial_at", "_pre_roll", "pre_roll_used", "reached_partial")
    buf = sp.UtteranceBuffer()
    buf.add(b"\x00\x00" * sp.SAMPLE_RATE)
    #: A second of digital silence reads exactly as a second of his voice.
    assert buf.seconds == pytest.approx(1.0)
    assert buf.lead_s == 0.0
    assert buf.truncated is False
    #: And nothing in `add` invented a measure from the samples: the clip is
    #: UNMEASURED until the VAD says otherwise.
    assert buf.peak_prob is None
