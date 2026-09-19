"""Task 51 probe: replay r8e90d718c26f's deltas through ClauseCutter.

Read-only. Reconstructs the session-side path (`_on_delta`'s tag carry +
`parse_tags`, then `ClauseCutter.feed`) and reports clause 0's emit_reason.
"""
import sys

from brain.gateway_voice.tts import ClauseCutter, open_tag_at
from brain.context.emotion_tags import parse_tags
from brain.turn.pacing import PacingConfig

RAW = (
    "[EMOTION:thinking] Looking. [LOOK:ryan]\n\n"
    "[EMOTION:thinking] Sitting at the desk, headphones on, both hands wrapped "
    "around the white mug. [LOOK:ryan] Which is the coffee you said was good. "
    "And I'm Reachy, not Rich — I still haven't worked out where that one "
    "came from."
)


def replay(deltas, *, first_min_chars, stop_after=None):
    cut = ClauseCutter(first_min_chars=first_min_chars)
    carry = ""
    at_head = True
    out = []
    for d in deltas:
        text = carry + d
        carry = ""
        start = open_tag_at(text)
        if start is not None:
            carry, text = text[start:], text[:start]
        speech, _tags = parse_tags(text, head=at_head)
        if text.strip():
            at_head = False
        for c in cut.feed(speech):
            out.append((str(c), c.reason))
            if stop_after is not None and len(out) >= stop_after:
                return out, cut
    if carry:
        speech, _ = parse_tags(carry, head=at_head)
        for c in cut.feed(speech):
            out.append((str(c), c.reason))
    for c in cut.flush():
        out.append((str(c), c.reason))
    return out, cut


def main():
    pac = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold",
                                 "BRAIN_FIRST_CLAUSE_MIN_S": "2.0",
                                 "BRAIN_FIRST_CLAUSE_RELEASE": "event"})
    deployed = pac.first_cut_min_chars(0, driven=True)
    print(f"PacingConfig(min_s=2.0).first_clause_min_chars = {pac.first_clause_min_chars}")
    print(f"session cutter first_min_chars (driven, hold) = {deployed}")
    print()
    chars = list(RAW)
    for floor in (0, deployed):
        out, cut = replay(chars, first_min_chars=floor)
        print(f"--- first_min_chars={floor}  (char-by-char deltas, n={len(chars)})")
        for i, (t, r) in enumerate(out):
            print(f"  clause {i}: reason={r!r} chars={len(t)} text={t!r}")
        print()


if __name__ == "__main__":
    main()
