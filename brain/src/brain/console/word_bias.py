"""Brief 722: the console's word list, its store row, its expansion, its helper.

`GET /api/turn/word_bias` shows the list as installed, what each entry turns
down (form by form), where it applies, and each entry's rate in the robot's
spoken replies before it was added and since. `POST /api/turn/word_bias/preview`
expands a list WITHOUT saving it: the card calls it before saving and shows
the forms and the shared-token warnings. `PUT /api/turn/word_bias` replaces
the list: 400 for a list `word_bias.check_entries` refuses, 409 while an
entry with a shared first token is not `acknowledged` (the warning, before
anything is written), else the `knobs` row `turn.word_bias`, a read-back, the
install on the running engine (`RunEngine.word_bias`, replaced whole) and ONE
ledger row `word_bias` with the old and new list. `GET
/api/turn/word_bias/helper` is the thirty words and phrases its spoken replies
used most in seven days, against his own rate.

Every store read here is synchronous and the routes run it on a worker thread
(`asyncio.to_thread`), as the sampling card's are: nothing reads the store on
the loop. The tokenisation is Tier A's own `/tokenize`, also off the loop.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from ..context.emotion_tags import strip_tags
from ..row_keys import is_his_words
from ..turn import word_bias as wb

log = logging.getLogger("brain.console.word_bias")

LEDGER_EVENT = wb.LEDGER_EVENT

#: The helper's window and the rate windows, in days.
HELPER_DAYS = 7
RATE_DAYS = 7

#: BRIEF 722 (coordinator's amend): the card's one line on what a strength is.
STRENGTH_LINE = ("A ban is the only setting that removes a word outright; light, "
                 "medium and strong only make it rarer.")

APPLIES_TO = ("applies to the spoken reply, its speculative start and the unprompted "
              "lines (SPEAKING); an entry ticked 'thinking' also reaches the inner "
              "voice's passes on the turn engine (THINKING). Never JUDGING or "
              "DESCRIBING, and not Tier B's thinking callers (another tokenizer). "
              "Takes effect on the next reply.")

COMMON_RULE = (f"a first token is SHARED when a common other word starts with it in "
               f"the same form: a word used at least {wb.COMMON_MIN} times in the last "
               f"{wb.COMMON_DAYS} days on this session (its spoken replies and his "
               f"voice and web turns), tokenised by Tier A's own /tokenize")

EXPANSION_RULE = ("each entry is sent in four forms: leading space as typed, leading "
                  "space capitalised, sentence-initial capitalised, bare lower case with "
                  "no space; light/medium/strong "
                  "bias each form's FIRST token only when it is not shared; ban sends "
                  "the forms as bad_words (the engine matches the whole sequence)")


# ------------------------------------------------------------------ validate


class WordBiasError(ValueError):
    """A list the API refuses (400), with the entry it names."""

    def __init__(self, message: str, *, index: int | None = None,
                 field: str | None = None, value: Any = None) -> None:
        super().__init__(message)
        self.index = index
        self.field = field
        self.value = value


def check_entries(raw: Any) -> list[dict[str, Any]]:
    """The typed entries, or `WordBiasError` (a 400). Nothing is tokenised."""
    if not isinstance(raw, list):
        raise WordBiasError("entries must be a list", field="entries", value=raw)
    if len(raw) > wb.MAX_ENTRIES:
        raise WordBiasError(f"at most {wb.MAX_ENTRIES} entries ({len(raw)} sent)",
                            field="entries", value=len(raw))
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, entry in enumerate(raw):
        if not isinstance(entry, Mapping):
            raise WordBiasError("an entry is an object", index=i, value=entry)
        unknown = sorted(set(entry) - {"text", "strength", "thinking", "shared",
                                       "acknowledged", "added_at"})
        if unknown:
            raise WordBiasError(f"unknown entry field(s): {', '.join(unknown)}",
                                index=i, field=unknown[0])
        text = wb.normalise(entry.get("text"))
        if not text or len(text) > wb.MAX_CHARS or not wb.ENTRY_RE.match(text):
            raise WordBiasError(
                f"text must be a word or a phrase of up to {wb.MAX_WORDS} words, letters "
                f"and apostrophes, at most {wb.MAX_CHARS} characters",
                index=i, field="text", value=entry.get("text"))
        key = text.lower()
        if key in seen:
            raise WordBiasError(f"{text!r} is listed twice", index=i, field="text",
                                value=text)
        seen.add(key)
        strength = entry.get("strength")
        if strength not in wb.STRENGTHS:
            raise WordBiasError(f"strength must be one of {', '.join(wb.STRENGTH_ORDER)}",
                                index=i, field="strength", value=strength)
        thinking = entry.get("thinking", False)
        if not isinstance(thinking, bool):
            raise WordBiasError("thinking is true or false", index=i, field="thinking",
                                value=thinking)
        shared = entry.get("shared", "skip")
        if shared not in ("skip", "include"):
            raise WordBiasError('shared is "skip" or "include"', index=i, field="shared",
                                value=shared)
        acknowledged = entry.get("acknowledged", False)
        if not isinstance(acknowledged, bool):
            raise WordBiasError("acknowledged is true or false", index=i,
                                field="acknowledged", value=acknowledged)
        out.append({"text": text, "strength": strength, "thinking": thinking,
                    "shared": shared, "acknowledged": acknowledged})
    return out


# ------------------------------------------------------------------ the row


def read_row(store: Any) -> Mapping[str, Any] | None:
    """Synchronous: a caller on the loop runs it on a worker thread."""
    return store.get("knobs", wb.KNOB)


def stored(row: Mapping[str, Any] | None) -> dict[str, Any]:
    return wb.load(None if row is None else row.get("value"))


def install(engine: Any, row: Mapping[str, Any] | None) -> dict[str, Any]:
    """Put the stored list on the running engine, whole. Returns the groups."""
    groups = wb.compile_groups(stored(row)["entries"])
    if engine is not None:
        engine.word_bias = groups
    return groups


def write(store: Any, row: Mapping[str, Any] | None, entries: Sequence[Mapping[str, Any]],
          *, writer: str) -> None:
    payload: dict[str, Any] = {"value": wb.dump({"entries": list(entries)})}
    if row is None:
        payload.update({"type": "str", "description": (
            "Brief 722: the console's word list (JSON), written by PUT "
            "/api/turn/word_bias; empty is nothing turned down."),
            "restart_required": 0})
    store.set("knobs", wb.KNOB, payload, writer=writer)


# ------------------------------------------------------------------ tokenize


class TierATokenizer:
    """`encode(text) -> (ids, token strings)` through Tier A's `/tokenize`
    (the served tokenizer, so the ids are the engine's). Blocking: called on
    a worker thread."""

    def __init__(self, base_url: str, model: str, *, timeout: float = 10.0) -> None:
        self.url = base_url.rstrip("/").removesuffix("/v1") + "/tokenize"
        self.model = model
        self.timeout = timeout

    def __call__(self, text: str) -> tuple[list[int], list[str]]:
        with httpx.Client(timeout=self.timeout) as client:
            r = client.post(self.url, json={"model": self.model, "prompt": text,
                                            "add_special_tokens": False,
                                            "return_token_strs": True})
        r.raise_for_status()
        data = r.json()
        return list(data["tokens"]), list(data["token_strs"])


def tokenizer_for(api: Any) -> wb.Encode | None:
    """The API's own (a test's) or Tier A's from the brain's config."""
    own = getattr(api, "word_bias_encode", None)
    if own is not None:
        return own
    cfg = getattr(getattr(api, "brain", None), "config", None)
    url = getattr(cfg, "tier_a_url", "") or ""
    if not url:
        return None
    return TierATokenizer(url, getattr(cfg, "tier_a_model", "tier-a"))


# ------------------------------------------------------------------ the corpus


def _iso(at: _dt.datetime) -> str:
    return at.astimezone(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _now(api: Any) -> _dt.datetime:
    clock = getattr(api, "word_bias_now", None)
    return clock() if clock is not None else _dt.datetime.now(_dt.UTC)


def read_corpus(store: Any, session_id: str,
                since: _dt.datetime) -> dict[str, list[dict[str, Any]]]:
    """`{"its": [...], "his": [...]}` rows `{ts, text}` on the session since
    `since`: its SPOKEN replies (`role='assistant'`, `speech_outcome='spoken'`)
    with their action tags stripped (`emotion_tags.strip_tags`), and his
    words (`row_keys.is_his_words`: voice and web, not superseded).
    Synchronous."""
    rows = store.read_sql(
        "SELECT ts, role, source, speech_outcome, text, superseded_by FROM turns "
        "WHERE session_id = ? AND ts >= ? ORDER BY id", (session_id, _iso(since)))
    its: list[dict[str, Any]] = []
    his: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        if d.get("role") == "assistant" and d.get("speech_outcome") == "spoken":
            #: The words spoken: the reply's action tags (`[EMOTION:happy]`,
            #: `[LOOK:ryan]`) are markup, never speech.
            its.append({"ts": d["ts"], "text": strip_tags(d.get("text") or "")})
        elif is_his_words(d):
            his.append({"ts": d["ts"], "text": d.get("text") or ""})
    return {"its": its, "his": his}


def common_from(corpus: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, int]:
    texts = [r["text"] for r in corpus["its"]] + [r["text"] for r in corpus["his"]]
    return dict(wb.common_words(texts))


def expand_all(entries: Sequence[Mapping[str, Any]], encode: wb.Encode,
               common: Mapping[str, int]) -> list[dict[str, Any]]:
    encoded = wb.encode_common(encode, common)
    return [wb.expand(e, encode, common, encoded) for e in entries]


# ------------------------------------------------------------------ views


def rates(entries: Sequence[Mapping[str, Any]], its: Sequence[Mapping[str, Any]],
          now: _dt.datetime) -> list[dict[str, Any]]:
    """Each entry's rate per 1,000 words of its spoken replies in the
    `RATE_DAYS` before it was added and since."""
    out = []
    for e in entries:
        added = e.get("added_at")
        if not added:
            out.append({"text": e["text"], "added_at": None, "before": None, "since": None})
            continue
        at = _dt.datetime.fromisoformat(added.replace("Z", "+00:00"))
        start = _iso(at - _dt.timedelta(days=RATE_DAYS))
        before = [r["text"] for r in its if start <= r["ts"] < added]
        since = [r["text"] for r in its if r["ts"] >= added]
        bu, bw = wb.count_phrase(before, e["text"])
        su, sw = wb.count_phrase(since, e["text"])
        out.append({"text": e["text"], "added_at": added,
                    "before": {"uses": bu, "words": bw, "per_1000": wb.per_thousand(bu, bw),
                               "replies": len(before)},
                    "since": {"uses": su, "words": sw, "per_1000": wb.per_thousand(su, sw),
                              "replies": len(since)}})
    return out


def describe(engine: Any, row: Mapping[str, Any] | None,
             corpus: Mapping[str, Sequence[Mapping[str, Any]]] | None,
             now: _dt.datetime) -> dict[str, Any]:
    entries = stored(row)["entries"]
    installed = getattr(engine, "word_bias", None) if engine is not None else None
    return {
        "entries": entries,
        "in_use": {g: {"logit_bias": v.get("logit_bias", {}), "bad_words": v.get("bad_words", [])}
                   for g, v in (installed or {}).items()},
        "rates": rates(entries, (corpus or {}).get("its", ()), now),
        "strengths": dict(wb.STRENGTHS),
        "strength_order": list(wb.STRENGTH_ORDER),
        "strength_line": STRENGTH_LINE,
        "limits": {"entries": wb.MAX_ENTRIES, "words": wb.MAX_WORDS,
                   "chars": wb.MAX_CHARS},
        "applies_to": APPLIES_TO,
        "expansion_rule": EXPANSION_RULE,
        "common_rule": COMMON_RULE,
        "speculative_decoding": wb.MTP_REFUSES_BIAS,
        "live": engine is not None,
    }


def helper(corpus: Mapping[str, Sequence[Mapping[str, Any]]], now: _dt.datetime,
           listed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    start = _iso(now - _dt.timedelta(days=HELPER_DAYS))
    its = [r["text"] for r in corpus["its"] if r["ts"] >= start]
    his = [r["text"] for r in corpus["his"] if r["ts"] >= start]
    have = {e["text"].lower() for e in listed}
    rows = wb.reached_for(its, his)
    for r in rows:
        r["listed"] = r["text"] in have
    return {"days": HELPER_DAYS, "its_replies": len(its), "his_turns": len(his),
            "its_words": sum(len(wb.words_of(t)) for t in its),
            "his_words": sum(len(wb.words_of(t)) for t in his),
            "rule": ("its spoken replies (role assistant, speech_outcome spoken) against "
                     "his voice and web turns, both on this session; ranked by its uses; "
                     "an item made only of function words is left out, as is one used "
                     "fewer than 5 times"),
            "top": rows}


__all__ = [
    "APPLIES_TO",
    "WordBiasError",
    "check_entries",
    "COMMON_RULE",
    "EXPANSION_RULE",
    "LEDGER_EVENT",
    "TierATokenizer",
    "common_from",
    "describe",
    "expand_all",
    "helper",
    "install",
    "rates",
    "read_corpus",
    "read_row",
    "stored",
    "tokenizer_for",
    "write",
]
