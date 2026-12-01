"""Brief 722: words it reaches for too often can be turned down.

Ryan, through planning: "can we put a setting the console for words with
negative modifiers? There are some things it too frequently goes for".

A CONSOLE LIST of `{text, strength}`: a word or a phrase of up to three words,
turned down `light`, `medium` or `strong` (a negative `logit_bias`) or `ban`
(vLLM's `bad_words`). Stored as ONE `knobs` row (`KNOB`, a JSON document),
written only by `PUT /api/turn/word_bias` (`brain/console/word_bias.py`),
installed on the running engine (`RunEngine.word_bias`, replaced whole) and
read at a run's FIRST request beside its sampling (`RunEngine._sampling_for`):
no store read on the loop, and the next reply carries it.

THE ENGINE HONOURS BOTH FIELDS (the stop check, from the engine's own source,
vllm 0.1.dev20073+g8e685d198 out of the `qwen38-flash` image):
`ChatCompletionRequest.logit_bias` and `.bad_words`
(`entrypoints/openai/chat_completion/protocol.py:219,300`) reach
`SamplingParams` (`protocol.py:742-743`); a bias is clamped to [-100, 100]
(`sampling_params.py:416,428`) and at most 1,024 biased tokens are kept per
request (`v1/worker/gpu/sample/logit_bias.py:11`); `bad_words` is at most
`VLLM_MAX_NUM_BAD_WORDS` = 128 sequences after tokenisation (`envs.py:1137`,
`sampling_params.py:690-716`). With speculative decoding ON a request carrying
`logit_bias` is REFUSED (`sampling_params.py:928-932`) while `bad_words` still
works (`v1/sample/rejection_sampler.py:329`); the live argv carries no
`--speculative-config` (`speculative_config=None` in the 2026-11-30 23:19Z
boot), so both are honoured today. `MTP_REFUSES_BIAS` keeps that on the page.

THE EXPANSION. An entry is written to the engine in four FORMS (`forms`):
with a leading space as typed, with a leading space capitalised,
sentence-initial (capitalised, no space), and bare (lower case, no space: the
form Tier A answered `still` in, token 41933, bench/722/control_722.txt).
Each form is tokenised by Tier A's own `/tokenize` (the served tokenizer, so
the ids are the engine's). A light,
medium or strong entry biases each form's FIRST token only, and only when
that token is not SHARED; a ban sends the form's words as `bad_words`, which
the engine matches as a whole token sequence.

"SHARED", AND HOW "COMMON" IS DECIDED. A form's turned-down token (its first
token; for a ban, its whole sequence) is shared when it is also the start of
a COMMON OTHER WORD in the same form: a word that appeared at least
`COMMON_MIN` times in the last `COMMON_DAYS` days of his live conversation on
'reachy' (the robot's spoken replies and his own voice and web turns), each
tokenised by the same `/tokenize` in that form. A frequency list from the
live words and not a vocabulary pass: the tokens that matter are the ones the
words he and it actually say begin with. A shared token is NOT biased unless
the entry says `"shared": "include"`, and the card warns BEFORE SAVING, naming
the five most frequent words it would also turn down (`PUT` answers 409 until
the entry is `acknowledged`).

WHERE IT APPLIES: SPEAKING by default (the reply, its speculative start, the
unprompted lines); an entry ticked `thinking` also reaches the inner voice's
passes on the turn engine. Never JUDGING or DESCRIBING (brief 721's table):
`sampling.request_kwargs` carries no word bias at all, and Tier B's thinking
callers are not reached (another tokenizer: these ids are Tier A's).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

#: The one `knobs` row the list lives in: a JSON document (`type` "str").
KNOB = "turn.word_bias"

#: The ledger event every change writes (old and new).
LEDGER_EVENT = "word_bias"

#: Strength -> the `logit_bias` on each turned-down token. A ban is not a
#: bias: it is `bad_words`, matched by the engine as the whole sequence. The
#: engine's sampler adds the bias BEFORE the temperature divides the logits
#: (`v1/sample/sampler.py`), so at the reply's 0.7 a light -2 is about x0.06
#: on that token's odds, a medium -5 about x0.0008 and a strong -15 about
#: x5e-10. A strength makes a word rarer; only a ban removes it outright: the
#: live control's -6 left a near-certain `still` in place 2 of 3.
STRENGTHS: dict[str, float | None] = {
    "light": -2.0,
    "medium": -5.0,
    "strong": -15.0,
    "ban": None,
}
STRENGTH_ORDER: tuple[str, ...] = ("light", "medium", "strong", "ban")

#: The engine's own bounds (the stop check): a bias is clamped to +-100.
BIAS_RANGE = (-100.0, 100.0)

#: What the page says when speculative decoding is turned on.
MTP_REFUSES_BIAS = ("vLLM refuses a request carrying logit_bias while speculative "
                    "decoding (MTP) is on (sampling_params.py:928-932); bad_words "
                    "still applies. The live engine runs without it.")

MAX_ENTRIES = 24
MAX_WORDS = 3
MAX_CHARS = 40
#: A word or phrase: letters and apostrophes, up to three words.
ENTRY_RE = re.compile(r"^[A-Za-z][A-Za-z'-]*(?: [A-Za-z][A-Za-z'-]*){0,2}$")

#: "Common": at least this many uses in the last `COMMON_DAYS` days.
COMMON_MIN = 3
COMMON_DAYS = 30
#: How many of the words a shared token would also turn down are named.
SHARED_NAMED = 5

#: The form kinds, in the card's order.
SPACE = "space"
SPACE_CAPITAL = "space_capital"
SENTENCE_INITIAL = "sentence_initial"
BARE = "bare"
FORM_KINDS: tuple[str, ...] = (SPACE, SPACE_CAPITAL, SENTENCE_INITIAL, BARE)
#: The kinds with no leading space: their batch is joined by newlines.
_NO_SPACE = (SENTENCE_INITIAL, BARE)

SPEAKING = "speaking"
THINKING = "thinking"

WORD_RE = re.compile(r"[a-z][a-z']*")


def normalise(text: Any) -> str:
    return " ".join(str(text).split()) if isinstance(text, str) else ""


#: The API boundary's validation (`check_entries`, `WordBiasError`, the 400s)
#: is the console's: `brain/console/word_bias.py`.


# ------------------------------------------------------------------ expand


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _low(text: str) -> str:
    first = text.split(" ", 1)[0]
    if first == "I" or first.startswith("I'"):
        return text
    return text[:1].lower() + text[1:]


def forms(text: str) -> list[tuple[str, str]]:
    """`[(kind, string)]`: leading space as typed (lower-cased first letter),
    leading space capitalised, sentence-initial, bare (lower case, no space).
    A duplicate string is kept once, under its first kind."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for kind, s in ((SPACE, " " + _low(text)), (SPACE_CAPITAL, " " + _cap(text)),
                    (SENTENCE_INITIAL, _cap(text)), (BARE, _low(text))):
        if s not in seen:
            seen.add(s)
            out.append((kind, s))
    return out


def word_form(kind: str, word: str) -> str:
    """A corpus word (lower case) in a form kind."""
    if kind == SPACE:
        return " " + word
    if kind == SPACE_CAPITAL:
        return " " + _cap(word)
    if kind == BARE:
        return word
    return _cap(word)


def split_words(ids: Sequence[int], strs: Sequence[str], kind: str) -> list[list[int]]:
    """The joined-text batch split back into one id list per word.

    The batch is `"".join(" " + w)` for the space kinds (a word starts at each
    token whose byte-level string starts with `Ġ`, the space byte) and
    `"\\n".join(w)` for the kinds with no space (`Ċ`, the newline byte, is
    its own token: the pre-tokenizer never joins a newline to letters)."""
    words: list[list[int]] = []
    if kind in _NO_SPACE:
        cur: list[int] = []
        for i, s in zip(ids, strs, strict=True):
            if s == "Ċ":
                words.append(cur)
                cur = []
            else:
                cur.append(i)
        words.append(cur)
        return words
    for i, s in zip(ids, strs, strict=True):
        if s.startswith("Ġ") or not words:
            words.append([i])
        else:
            words[-1].append(i)
    return words


def joined(kind: str, words: Sequence[str]) -> str:
    forms_ = [word_form(kind, w) for w in words]
    return "\n".join(forms_) if kind in _NO_SPACE else "".join(forms_)


def common_words(texts: Iterable[str], *, min_count: int = COMMON_MIN) -> Counter[str]:
    """Lower-case words used at least `min_count` times."""
    counts: Counter[str] = Counter()
    for text in texts:
        counts.update(WORD_RE.findall((text or "").lower()))
    return Counter({w: n for w, n in counts.items() if n >= min_count})


#: `encode(text) -> (ids, token strings)`: Tier A's `/tokenize`, or a test's.
Encode = Callable[[str], tuple[list[int], list[str]]]


def encode_common(encode: Encode, common: Mapping[str, int]) -> dict[str, dict[str, list[int]]]:
    """`{kind: {word: ids}}`: every common word tokenised in every form kind,
    one batch per kind."""
    words = sorted(common)
    out: dict[str, dict[str, list[int]]] = {}
    for kind in FORM_KINDS:
        if not words:
            out[kind] = {}
            continue
        ids, strs = encode(joined(kind, words))
        pieces = split_words(ids, strs, kind)
        if len(pieces) != len(words):
            raise RuntimeError(f"the {kind} batch split into {len(pieces)} words, "
                               f"not {len(words)}")
        out[kind] = dict(zip(words, pieces, strict=True))
    return out


def expand(entry: Mapping[str, Any], encode: Encode, common: Mapping[str, int],
           encoded: Mapping[str, Mapping[str, list[int]]]) -> dict[str, Any]:
    """The entry with its forms: ids, the turned-down token(s), the common
    words it would also turn down (most frequent first), and whether it is
    biased. Pure given `encode`."""
    phrase = entry["text"].lower()
    #: The entry's own word is not "another" word, nor is its contraction or
    #: possessive (`one's`, `it'll`): the same word with a clitic split off.
    def own(word: str) -> bool:
        return word == phrase or word.split("'", 1)[0] == phrase
    ban = entry["strength"] == "ban"
    out_forms: list[dict[str, Any]] = []
    for kind, s in forms(entry["text"]):
        ids, strs = encode(s)
        turned = list(ids) if ban else list(ids[:1])
        also = [w for w, wids in encoded.get(kind, {}).items()
                if not own(w) and wids[:len(turned)] == turned
                and not (ban and len(wids) == len(turned))]
        also.sort(key=lambda w: (-common.get(w, 0), w))
        shared = bool(also)
        out_forms.append({
            "kind": kind, "form": s, "ids": list(ids), "tokens": list(strs),
            "turned": turned, "turned_tokens": list(strs[:len(turned)]),
            "shared_with": also[:SHARED_NAMED], "shared_count": len(also),
            "biased": (not shared) or entry.get("shared") == "include",
        })
    return {**{k: entry[k] for k in ("text", "strength", "thinking", "shared")},
            "forms": out_forms}


def warnings(expanded: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One warning per entry with a shared form: the token(s) and the five
    words it would also turn down. The card shows these BEFORE saving."""
    out: list[dict[str, Any]] = []
    for i, e in enumerate(expanded):
        shared = [f for f in e["forms"] if f["shared_with"]]
        if not shared:
            continue
        words: list[str] = []
        for f in shared:
            words.extend(w for w in f["shared_with"] if w not in words)
        out.append({
            "index": i, "text": e["text"],
            "tokens": ["".join(f["turned_tokens"]) for f in shared],
            "would_also_turn_down": words[:SHARED_NAMED],
            "will_bias_shared": e.get("shared") == "include",
            "message": (f"{e['text']!r}: its first token is shared; turning it down would "
                        f"also turn down {', '.join(words[:SHARED_NAMED])}. "
                        + ("It will be turned down anyway (shared: include)."
                           if e.get("shared") == "include" else
                           "That form will NOT be biased (shared: skip)." if not
                           e["strength"] == "ban" else
                           "That form will NOT be banned (shared: skip).")),
        })
    return out


# ------------------------------------------------------------------ compile


def compile_groups(entries: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """`{group: {"logit_bias": {id: bias}, "bad_words": [...], "entries": [...]}}`
    for SPEAKING and (ticked entries) THINKING, from expanded entries. Two
    entries on one token keep the stronger bias."""
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        groups = [SPEAKING] + ([THINKING] if e.get("thinking") else [])
        bias = STRENGTHS[e["strength"]]
        for group in groups:
            g = out.setdefault(group, {"logit_bias": {}, "bad_words": [], "entries": []})
            g["entries"].append({"text": e["text"], "strength": e["strength"]})
            for f in e.get("forms", ()):
                if not f.get("biased"):
                    continue
                if bias is None:
                    word = f["form"]
                    if word not in g["bad_words"]:
                        g["bad_words"].append(word)
                    continue
                key = str(int(f["turned"][0]))
                g["logit_bias"][key] = min(bias, g["logit_bias"].get(key, 0.0))
    return out


def request_fields(installed: Mapping[str, Any] | None, work: str) -> dict[str, Any]:
    """The request fields a run of `work` carries: `logit_bias` and/or
    `bad_words`, each only when non-empty. JUDGING and DESCRIBING (and any
    other work) carry nothing."""
    if work not in (SPEAKING, THINKING):
        return {}
    g = (installed or {}).get(work) or {}
    out: dict[str, Any] = {}
    if g.get("logit_bias"):
        out["logit_bias"] = dict(g["logit_bias"])
    if g.get("bad_words"):
        out["bad_words"] = list(g["bad_words"])
    return out


def entries_for(installed: Mapping[str, Any] | None, work: str) -> list[dict[str, Any]]:
    if work not in (SPEAKING, THINKING):
        return []
    return [dict(e) for e in ((installed or {}).get(work) or {}).get("entries", ())]


# ------------------------------------------------------------------ the row


def load(value: Any) -> dict[str, Any]:
    """The stored document, or an empty list. A row that does not parse is
    empty (and the mount logs it), never a half-installed list."""
    if value is None or value == "":
        return {"entries": []}
    doc = json.loads(value) if isinstance(value, str) else value
    if not isinstance(doc, Mapping) or not isinstance(doc.get("entries"), list):
        raise ValueError("the word_bias row is not {\"entries\": [...]}")
    return {"entries": [dict(e) for e in doc["entries"]]}


def dump(doc: Mapping[str, Any]) -> str:
    return json.dumps({"entries": list(doc.get("entries", ()))}, ensure_ascii=False,
                      sort_keys=True)


def summary(entries: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """An entry as the ledger row carries it: no ids."""
    return [{"text": e["text"], "strength": e["strength"], "thinking": bool(e.get("thinking")),
             "shared": e.get("shared", "skip"),
             "biased_forms": [f["form"] for f in e.get("forms", ()) if f.get("biased")]}
            for e in entries]


# ------------------------------------------------------------------ rates


STOPWORDS = frozenset("""
a about above after again against all am an and any are aren't as at be because been
before being below between both but by can can't cannot could couldn't did didn't do does
doesn't doing don't down during each few for from further had hadn't has hasn't have
haven't having he he'd he'll he's her here here's hers herself him himself his how how's
i i'd i'll i'm i've if in into is isn't it it's its itself let's me more most mustn't my
myself no nor not of off on once only or other ought our ours ourselves out over own same
shan't she she'd she'll she's should shouldn't so some such than that that's the their
theirs them themselves then there there's these they they'd they'll they're they've this
those through to too under until up very was wasn't we we'd we'll we're we've were weren't
what what's when when's where where's which while who who's whom why why's with won't
would wouldn't you you'd you'll you're you've your yours yourself yourselves will just
""".split())


def words_of(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower())


def count_phrase(texts: Iterable[str], phrase: str) -> tuple[int, int]:
    """`(uses, words)`: whole-word, case-blind uses of `phrase` in `texts`."""
    target = phrase.lower().split()
    n = len(target)
    uses = total = 0
    for text in texts:
        w = words_of(text)
        total += len(w)
        uses += sum(1 for i in range(len(w) - n + 1) if w[i:i + n] == target)
    return uses, total


def per_thousand(uses: int, words: int) -> float | None:
    return None if words == 0 else round(1000.0 * uses / words, 3)


def reached_for(its: Sequence[str], his: Sequence[str], *, top: int = 30,
                min_uses: int = 5) -> list[dict[str, Any]]:
    """THE HELPER: the words and two- and three-word phrases its spoken replies
    used most, against his own rate. Ranked by its uses; an item made only of
    function words (`STOPWORDS`) is left out, as is a phrase used fewer than
    `min_uses` times. Each carries both rates per 1,000 words."""
    def grams(texts: Sequence[str]) -> tuple[Counter[str], int]:
        c: Counter[str] = Counter()
        total = 0
        for t in texts:
            w = words_of(t)
            total += len(w)
            for n in (1, 2, 3):
                for i in range(len(w) - n + 1):
                    g = w[i:i + n]
                    if all(x in STOPWORDS for x in g):
                        continue
                    c[" ".join(g)] += 1
        return c, total

    its_c, its_n = grams(its)
    his_c, his_n = grams(his)
    rows = []
    for g, uses in its_c.items():
        if uses < min_uses:
            continue
        its_rate = per_thousand(uses, its_n) or 0.0
        his_rate = per_thousand(his_c.get(g, 0), his_n)
        rows.append({"text": g, "words": len(g.split()), "its_uses": uses,
                     "its_per_1000": its_rate, "his_uses": his_c.get(g, 0),
                     "his_per_1000": his_rate,
                     "ratio": (None if not his_rate else round(its_rate / his_rate, 2))})
    rows.sort(key=lambda r: (-r["its_uses"], r["text"]))
    return rows[:top]


__all__ = [
    "BIAS_RANGE",
    "COMMON_DAYS",
    "COMMON_MIN",
    "FORM_KINDS",
    "KNOB",
    "LEDGER_EVENT",
    "MAX_ENTRIES",
    "MTP_REFUSES_BIAS",
    "SPEAKING",
    "STRENGTHS",
    "STRENGTH_ORDER",
    "THINKING",
    "common_words",
    "compile_groups",
    "count_phrase",
    "dump",
    "encode_common",
    "entries_for",
    "expand",
    "forms",
    "load",
    "per_thousand",
    "reached_for",
    "request_fields",
    "split_words",
    "summary",
    "warnings",
]
