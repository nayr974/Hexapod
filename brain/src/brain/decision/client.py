"""The decision engine's client: one call, a budget, and a counted fail-open.

Task 158 step 3.

**THERE IS NO CODE DEFAULT FOR THE ADDRESS.** `BRAIN_DECISION_URL` comes from
the environment or `DecisionClient.from_env` returns None and says why. Task
147 B.2 is the reason and it cost an hour: a hardcoded `192.168.200.2` outlived
the cable it named, and every consumer carrying it went on calling a dead host
while each one's own health check passed. An address this box cannot know is an
address this module must not invent. `BRAIN_DECISION_KEY` is the same: the
service answers 401 without it, and a client that silently sends none would
turn a configuration mistake into a per-call failure.

**THE BUDGET IS TOTAL FROM TASK 166, AND WAS NOT BEFORE.** 250 ms covers
connect, send, the forward pass and the read, as ONE deadline on the monotonic
clock, enforced by the caller's wait and not by the socket. Until 166 this
sentence was false of the line below it: `open(req, timeout=self.budget_s)`
hands `timeout=` to the CONNECTION, so connect got its own 250 ms and each read
got its own, and a peer that accepted and then dribbled the body a few bytes at
a time -- resetting the socket timeout on every read -- was bounded not by the
budget but by how many reads the peer chose to make (gx10-1's read,
2026-10-13; the two of us corrected this sentence independently and this is the
one version). The per-operation timeout stays as the WORKER's own backstop; the
total deadline is what the loop sees, and `latency_ms` on the row is the number
taken across the whole call, which is what would have shown the old behaviour.

Results 157 measured p50 109 ms and p95 114 ms at 274 input tokens, and p95
within 6 ms of p50 at every length -- and those are THE UNIT'S RESPONSE TIME,
which equalled the loop stall only while this call was synchronous on the loop
and stops describing it from 166 (results 158 section 11). Nothing is
sampled and nothing is generated, so the work is one forward pass whose size is
known before it starts. A budget of 250 ms is therefore ~2.2x the measured p95
PER OPERATION and not a guess; a call that misses it is not slow, it is wrong,
and the live path takes over.

**THE REASON BUCKETS DO NOT MEAN WHAT THEIR NAMES SUGGEST.** `urllib` wraps a
connect-phase `OSError` into `URLError`, which is not a `TimeoutError`, so
`except TimeoutError` below cannot see a connect timeout at all. Net:
`timeout` fires on the READ phase only, and `connect` conflates "refused at
~0 ms" with "host away, the whole budget burned". The elapsed ms on each
warning line is what tells those two apart; the names are left alone because
`FALLBACK_REASONS` is a CLOSED set the row's `fallback_reason` is grouped by,
and renaming or re-bucketing would make every existing count unreadable.

**EVERY FAILURE IS THE SAME ANSWER: None.** The caller then runs the path it
runs today and writes a row with `fallback: true` and the reason, so the
degradation has a count rather than a silence. `None` is never "no opinion" --
it is "ask the old path", which is what `consumed: false` records.

**NO TEXT LEAVES THIS MODULE IN A ROW OR A LOG LINE.** The state goes to the
engine and nowhere else; what is recorded is its LENGTH. `rows.decision_row`
refuses a `state` or `text` key outright, and this module logs no body.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)

#: The `-b`/`-ub` bound the unit is started with is 4096 TOKENS
#: (`deploy/gx10-2/decision-d3-flash.service`). The attention is bidirectional,
#: so a prompt over the bound would be chunked and the window cut at every
#: boundary -- a silently worse answer rather than an error, which is the shape
#: this repository keeps paying for. This cap is in CHARACTERS and deliberately
#: far under: 8000 chars is about 2000 tokens, leaving the question's own
#: ~150-270 tokens and the whole rest of the window as slack. A state over it is
#: refused here, by the consumer that can still fall back, rather than truncated
#: by a server that cannot.
DECISION_MAX_STATE_CHARS = 8000

#: The total wall budget for one `decide`, in seconds.
DECISION_BUDGET_S = 0.250

#: Why a call did not decide. A CLOSED set: the row's `fallback_reason` is
#: grouped by it, so a free string would make the fallback count unreadable.
REASON_TIMEOUT = "timeout"
REASON_HTTP = "http"
REASON_CONNECT = "connect"
REASON_MALFORMED = "malformed"
REASON_TOO_LONG = "state_too_long"
REASON_NOT_CONFIGURED = "not_configured"
#: TASK 166: the SYNC caller's answer. `ResponseDecider.verdict` is reached from
#: `Answerer.score` <- `MomentTask.tick` <- the run loop, sync the whole way, so
#: it cannot await: it submits the call to the worker and takes the fallback at
#: once rather than stalling the loop that carries his voice. A result that
#: arrives after the act was scored is counted here and used by the next ask for
#: the same act, which is the cost the brief named and section 4 of results 166
#: states exactly.
REASON_DEFERRED = "deferred"
#: A deferred call that came back with no answer. ITS OWN KEY and not a second
#: increment of the worker's reason: the worker notes `timeout`/`http`/`connect`
#: in its own thread between the caller's ticks, so a consumer reading the delta
#: across its own call sees nothing move and cannot tell a silent failure from
#: a success (`ResponseDecider`'s "returned None and noted no reason", task 166).
REASON_DEFERRED_FAILED = "deferred_failed"
FALLBACK_REASONS: tuple[str, ...] = (
    REASON_TIMEOUT, REASON_HTTP, REASON_CONNECT, REASON_MALFORMED,
    REASON_TOO_LONG, REASON_NOT_CONFIGURED, REASON_DEFERRED,
    REASON_DEFERRED_FAILED,
)


def _elapsed_ms(t0: float) -> int:
    """One expression for the call's own elapsed, so its five readers (the four
    failure lines and the `Decision`'s own `latency_ms`) cannot drift apart."""
    return int(round((time.perf_counter() - t0) * 1000.0))


def _peer(url: str) -> str:
    """`host:port` and NOTHING else, for the warning lines.

    The PATH is deliberately dropped: an operator needs to tell a wrong
    address from a wrong key, and host:port is the whole of that. The key is
    never logged, not even its length, which is why no caller of this is
    allowed to append one.
    """
    return urllib.parse.urlsplit(url).netloc or "<unparsed>"


class DecisionUnavailable(Exception):
    """Raised only by `DecisionClient(...)` on a missing address or key.

    It is never raised by `decide`: a call that fails at runtime returns None
    so the live path runs. This exists so a MISCONFIGURATION is loud at
    construction, where someone is watching, instead of quiet on every turn.
    """


@dataclass(frozen=True)
class Question:
    """One closed question. 2 to 6 options, by the engine's own shape."""

    kind: str
    instructions: str
    options: tuple[str, ...]

    def __post_init__(self) -> None:
        if not 2 <= len(self.options) <= 6:
            raise ValueError(
                f"{self.kind}: a decision takes 2 to 6 options, got {len(self.options)}")
        if len(set(self.options)) != len(self.options):
            raise ValueError(f"{self.kind}: the options repeat: {self.options}")
        if not self.instructions.strip():
            raise ValueError(f"{self.kind}: the instructions are empty")


@dataclass(frozen=True)
class Decision:
    """What came back. `probs` sums to 1; `chosen` is its argmax."""

    kind: str
    chosen: str
    probs: Mapping[str, float]
    latency_ms: int
    state_chars: int

    @property
    def top_p(self) -> float:
        return float(self.probs[self.chosen])

    def clears(self, min_p: float) -> bool:
        """Is the top option at or above the floor? The consume test.

        `>=` and not `>`: a threshold a caller sets to 0.8 means 0.8 is
        enough, and an exclusive compare would make the documented default
        mean something a reader has to derive.
        """
        return self.top_p >= float(min_p)


def _url_and_key(get: Any) -> tuple[str, str]:
    url = (get("BRAIN_DECISION_URL", "") or "").strip()
    key = (get("BRAIN_DECISION_KEY", "") or "").strip()
    if not url:
        raise DecisionUnavailable(
            "BRAIN_DECISION_URL is not set and this module has NO default: an "
            "address a box cannot know is an address it must not invent (147 B.2)")
    if not key:
        raise DecisionUnavailable(
            "BRAIN_DECISION_KEY is not set; the service answers 401 without it "
            "and a keyless client would fail on every call instead of at boot")
    return url.rstrip("/"), key


class DecisionClient:
    """One connection, one budget, no opinions of its own."""

    def __init__(self, url: str, key: str, *,
                 budget_s: float = DECISION_BUDGET_S,
                 max_state_chars: int = DECISION_MAX_STATE_CHARS,
                 opener: Any = None) -> None:
        if not url or not key:
            raise DecisionUnavailable("a decision client needs both a url and a key")
        self.url = url.rstrip("/")
        self._key = key
        self.budget_s = float(budget_s)
        self.max_state_chars = int(max_state_chars)
        #: ONE OPENER OBJECT, AND NO CONNECTION REUSE. `urllib` builds a fresh
        #: `HTTPConnection` per `open()` and sends `Connection: close`, so
        #: every call pays a new TCP handshake inside its own connect timeout;
        #: nothing here outlives a turn. The opener is held only so a test can
        #: pass a stub in its place. Pooling would mean a client that keeps
        #: connections (httpx, as `brain.gateway` uses), not a second opener.
        #: This comment used to end "so the connection is not rebuilt per
        #: turn", which is the opposite of what urllib does; corrected
        #: independently on both boxes 2026-10-13 and kept as one version.
        self._opener = opener or urllib.request.build_opener()
        #: `host:port`, computed once, for the failure lines. Never the key.
        self._peer = _peer(self.url)
        self.calls = 0
        self.fallbacks: dict[str, int] = {}
        #: TASK 166. The call runs HERE and not on the caller's thread, so the
        #: brain's event loop is never inside a socket read. Lazy, because a
        #: client built on a box that never asks a question should spawn no
        #: thread; one worker, because the two consumers are serialised by the
        #: tick anyway and a pool would only hide a backlog.
        self._pool: Any = None
        #: Futures by call key, so a deferred answer is collectable by the next
        #: ask for the SAME act rather than discarded or awaited.
        self._inflight: dict[str, Any] = {}
        #: A worker still inside a socket operation when the loop gave up. It
        #: is COUNTED, NOT JOINED: joining it is the stall this task removes.
        #: Non-zero here means the service is slower than the budget, which is
        #: a reading about the service and not about the loop.
        self.abandoned = 0
        #: Submissions whose answer was not waited for (the sync caller).
        self.deferred = 0

    @classmethod
    def from_env(cls, get: Any, **kw: Any) -> DecisionClient | None:
        """The constructor the app uses. None (logged) rather than a raise, so a
        brain with the knobs off and no url configured still boots."""
        try:
            url, key = _url_and_key(get)
        except DecisionUnavailable as exc:
            log.info("decision: no client (%s)", exc)
            return None
        return cls(url, key, **kw)

    def _note(self, reason: str) -> None:
        self.fallbacks[reason] = self.fallbacks.get(reason, 0) + 1

    # -- the three entry points -------------------------------------------
    #
    # `decide` BLOCKS the calling thread and is the primitive the worker runs.
    # `decide_async` is for a caller on the event loop. `decide_nowait` is for a
    # caller that is sync all the way down to the loop and so can neither block
    # nor await. No production code calls `decide` directly -- pinned by
    # `tests/rules/test_decision_off_the_loop.py`, because a sync call from a
    # coroutine is exactly the fault this task removes and it would come back
    # silently.

    def _worker(self) -> Any:
        from concurrent.futures import ThreadPoolExecutor

        if self._pool is None:
            self._pool = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="decision")
        return self._pool

    def _submit(self, state: str, question: Question) -> Any:
        return self._worker().submit(self.decide, state, question)

    async def decide_async(self, state: str, question: Question
                           ) -> Decision | None:
        """The ASYNC caller's entry: one TOTAL deadline, nothing on the loop.

        TASK 166. `WorthDecider.ask` is reached from `perform._words`, which is
        a coroutine, so this is the shape the brief asks for: the socket work
        runs in the worker and the loop waits with `asyncio.wait_for`, whose
        timeout is the whole budget measured by the loop's own clock.

        **A MISSED DEADLINE ABANDONS THE WORKER AND DOES NOT JOIN IT.** Joining
        is the stall this task exists to remove: a peer that accepts and then
        dribbles is bounded by nothing, so a `future.result()` after the
        timeout would put the loop straight back inside the read it just
        escaped. The worker is counted in `abandoned` and the answer it may
        still produce is dropped.
        """
        import asyncio

        loop_t0 = time.monotonic()
        future = self._submit(state, question)
        try:
            return await asyncio.wait_for(
                asyncio.wrap_future(future), timeout=self.budget_s)
        except TimeoutError:  # asyncio.TimeoutError is this, 3.11+
            self._note(REASON_TIMEOUT)
            if not future.done():
                self.abandoned += 1
            log.warning(
                "decision: %s gave up after %.0f ms (budget %.0f ms); the "
                "worker is abandoned, not joined",
                question.kind, (time.monotonic() - loop_t0) * 1000.0,
                self.budget_s * 1000.0)
            return None

    def decide_nowait(self, state: str, question: Question, *, key: str
                      ) -> Decision | None:
        """The SYNC caller's entry: collect a ready answer, or submit and defer.

        TASK 166. `ResponseDecider.verdict` is reached from `Answerer.score` <-
        `MomentTask.tick` <- the run loop, with no `await` anywhere on the way,
        so it can neither block the loop nor wait for the worker. It asks for
        the answer to THIS act (`key`): if a previous ask already submitted it
        and the worker has finished, the answer is here; otherwise the call is
        submitted and the caller takes its fallback NOW, counted as `deferred`.

        **WHAT THIS COSTS, SAID RATHER THAN HIDDEN.** An act scored in the same
        tick as its submission is scored on the fallback, and the decider's
        input for that act is lost unless something asks again with the same
        key. Keeping the act pending one more tick would recover it and is a
        change to the POSTERIOR's timing, which this task does not own; results
        166 section 4 states the loss and names it as the open question.
        """
        ready = self._inflight.get(key)
        if ready is not None and ready.done():
            del self._inflight[key]
            try:
                answer = ready.result()
            except Exception:  # noqa: BLE001 - an opinion never costs a turn
                self._note(REASON_MALFORMED)
                log.warning("decision: %s worker raised", question.kind,
                            exc_info=True)
                return None
            if answer is None:
                #: **THE WORKER ALREADY NOTED ITS OWN REASON, AND IT DID SO
                #: BETWEEN THE TICKS.** A consumer that reads the delta across
                #: its own call -- which is this repo's own rule, count the
                #: outcome the owner recorded -- cannot see a counter that
                #: moved while it was not looking, and `ResponseDecider`
                #: warned "the client returned None and noted no reason" on
                #: exactly that. So the collect notes a reason of its own, in
                #: the tick that OBSERVES the failure, and the worker's note
                #: stays as the record of which failure it was. The two
                #: together double-count a failed deferred call in
                #: `fallbacks`, which is why `deferred_failed` is its own key
                #: rather than a second increment of the worker's reason.
                self._note(REASON_DEFERRED_FAILED)
                return None
            return answer
        if ready is None:
            self._inflight[key] = self._submit(state, question)
        self.deferred += 1
        self._note(REASON_DEFERRED)
        return None

    def close(self) -> None:
        """Let the worker go. Abandoned calls are not waited for."""
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None

    def decide(self, state: str, question: Question) -> Decision | None:
        """One question, one answer, or None and a counted reason. **BLOCKS.**

        NEVER RAISES. Every caller is on a path the robot is already walking,
        and an exception here would turn an opinion into an outage.

        **THIS IS THE WORKER'S BODY AND MUST NOT BE CALLED FROM THE EVENT
        LOOP** (task 166). It is kept public because it is the whole behaviour
        under test -- the wire shape, the five reasons, the vector assertion --
        and a sync caller that is not on the loop may use it; the pin that no
        production path does is in
        `tests/rules/test_decision_off_the_loop.py`.
        """
        self.calls += 1
        if len(state) > self.max_state_chars:
            #: Refused HERE rather than sent: over the `-b` bound the server
            #: chunks the prefill and cuts the bidirectional window, which
            #: returns a worse answer with no error attached to it.
            self._note(REASON_TOO_LONG)
            log.warning("decision: %s state is %d chars, over the %d bound",
                        question.kind, len(state), self.max_state_chars)
            return None

        body = json.dumps(request_body(state, question)).encode()
        req = urllib.request.Request(
            self.url + "/v1/systemone", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self._key}"})
        t0 = time.perf_counter()
        try:
            with self._opener.open(req, timeout=self.budget_s) as resp:
                payload = json.loads(resp.read().decode())
        #: **EVERY REASON GETS A LINE, AND NONE OF THEM CARRIES CONTENT.**
        #: These three used to `_note` and return in silence, so a brain
        #: started with the wrong key answered 401 on every call, counted it
        #: under `http`, and produced NO journal output at all -- a degradation
        #: whose only symptom is an absence, which a log-level count cannot
        #: find. The line carries the reason, the elapsed ms (the one thing
        #: that separates a refusal from a burned budget inside `connect`) and
        #: `host:port`. It carries NO response body, no request payload, no
        #: state, and no key, not even its length.
        except TimeoutError:
            self._note(REASON_TIMEOUT)
            log.warning("decision: %s gave up, %s after %d ms (%s)",
                        question.kind, REASON_TIMEOUT, _elapsed_ms(t0),
                        self._peer)
            return None
        except urllib.error.HTTPError as exc:
            #: The STATUS is logged and the BODY is not: a 4xx here is a
            #: configuration fault (401 is a wrong or missing key) and a 5xx is
            #: the engine's, and both are the live path either way -- but a
            #: reader cannot tell them apart without the code.
            self._note(REASON_HTTP)
            log.warning("decision: %s refused, %s %s after %d ms (%s)",
                        question.kind, REASON_HTTP, exc.code, _elapsed_ms(t0),
                        self._peer)
            return None
        except (urllib.error.URLError, OSError):
            self._note(REASON_CONNECT)
            log.warning("decision: %s unreachable, %s after %d ms (%s)",
                        question.kind, REASON_CONNECT, _elapsed_ms(t0),
                        self._peer)
            return None
        except Exception:  # noqa: BLE001 - an opinion never costs a turn
            self._note(REASON_MALFORMED)
            log.warning("decision: %s raised", question.kind, exc_info=True)
            return None
        latency_ms = _elapsed_ms(t0)

        probs = _probabilities(payload, question)
        if probs is None:
            self._note(REASON_MALFORMED)
            #: The answer's SHAPE was wrong and the answer itself is not
            #: logged: `_probabilities` refuses six different shapes and any of
            #: them could carry text the engine echoed back.
            log.warning("decision: %s answered a shape this client refuses, "
                        "%s after %d ms (%s)", question.kind, REASON_MALFORMED,
                        latency_ms, self._peer)
            return None
        chosen = max(probs, key=lambda k: probs[k])
        return Decision(kind=question.kind, chosen=chosen, probs=probs,
                        latency_ms=latency_ms, state_chars=len(state))


def request_body(state: str, question: Question) -> dict[str, Any]:
    """The exact wire shape, as its own function so a test can byte-compare it.

    `criteria` maps each option to null: the option KEYS are the vocabulary and
    a description per option would be a second place for the question to live.
    """
    return {
        "state": state,
        "questions": {
            question.kind: {
                "type": "choice",
                "instructions": question.instructions,
                "criteria": {opt: None for opt in question.options},
            }
        },
    }


def _probabilities(payload: Any, question: Question) -> dict[str, float] | None:
    """The answer, or None if it is not the shape that was asked for.

    **ASSERTED, NOT TRUSTED.** The option set must be exactly the one sent, each
    value must be a real number in [0, 1], and the vector must sum to 1 within
    1e-3. A server that answered a different question, or answered with a
    string, or returned a partial vector, is a fallback and not a decision --
    and silently accepting a partial vector would make `chosen` the argmax of
    whatever happened to arrive.
    """
    try:
        answers = payload["answers"][question.kind]
        probs = answers["probabilities"]
        if set(probs) != set(question.options):
            return None
        out: dict[str, float] = {}
        for key, value in probs.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return None
            if not 0.0 <= float(value) <= 1.0:
                return None
            out[str(key)] = float(value)
        if abs(sum(out.values()) - 1.0) > 1e-3:
            return None
        return out
    except (KeyError, TypeError, ValueError):
        return None


def options_of(questions: Sequence[Question]) -> dict[str, tuple[str, ...]]:
    """Every question's vocabulary, for the results file and the row reader."""
    return {q.kind: q.options for q in questions}
