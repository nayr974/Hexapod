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

**THE BUDGET IS TOTAL, NOT PER-CONNECT.** 250 ms covers connect, send, the
forward pass and the read. Results 157 measured p50 109 ms and p95 114 ms at
274 input tokens, and p95 within 6 ms of p50 at every length -- nothing is
sampled and nothing is generated, so the work is one forward pass whose size is
known before it starts. A budget of 250 ms is therefore ~2.2x the measured p95
and not a guess; a call that misses it is not slow, it is wrong, and the live
path takes over.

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
FALLBACK_REASONS: tuple[str, ...] = (
    REASON_TIMEOUT, REASON_HTTP, REASON_CONNECT, REASON_MALFORMED,
    REASON_TOO_LONG, REASON_NOT_CONFIGURED,
)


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
        #: One opener, reused, so the connection is not rebuilt per turn.
        self._opener = opener or urllib.request.build_opener()
        self.calls = 0
        self.fallbacks: dict[str, int] = {}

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

    def decide(self, state: str, question: Question) -> Decision | None:
        """One question, one answer, or None and a counted reason.

        NEVER RAISES. Every caller is on a path the robot is already walking,
        and an exception here would turn an opinion into an outage.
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
        except TimeoutError:
            self._note(REASON_TIMEOUT)
            return None
        except urllib.error.HTTPError:
            #: The status is NOT logged with the body; a 4xx here is a
            #: configuration fault and a 5xx is the engine's, and both are the
            #: live path either way.
            self._note(REASON_HTTP)
            return None
        except (urllib.error.URLError, OSError):
            self._note(REASON_CONNECT)
            return None
        except Exception:  # noqa: BLE001 - an opinion never costs a turn
            self._note(REASON_MALFORMED)
            log.warning("decision: %s raised", question.kind, exc_info=True)
            return None
        latency_ms = int(round((time.perf_counter() - t0) * 1000.0))

        probs = _probabilities(payload, question)
        if probs is None:
            self._note(REASON_MALFORMED)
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
