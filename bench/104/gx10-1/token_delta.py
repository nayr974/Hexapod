#!/usr/bin/env python3
"""Task 104 Part B: the token delta of the TOOLS.md placeholder rewrite.

Tokenises with the ENGINE's own /tokenize (the aligner's instrument), not with
a local tokenizer that could be a different revision.  `add_special_tokens`
false on every call, so the delta is text and not a chat template.

A tokenize is not a completion: no slot, no decode, no effect on Ryan's turn
beyond one short request.  Run with the engine serving.
"""
from __future__ import annotations
import json, pathlib, sys, urllib.request

URL = "http://127.0.0.1:18300/tokenize"
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]


def ntok(text: str) -> int:
    body = json.dumps({"prompt": text, "add_special_tokens": False}).encode()
    req = urllib.request.Request(URL, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())["count"]


def main() -> int:
    old = (HERE / "section-old.md").read_text()
    new = (HERE / (sys.argv[1] if len(sys.argv) > 1 else "section-new.md")).read_text()
    tools = (REPO / "prompts" / "TOOLS.md").read_text()
    if old not in tools:
        print("REFUSING: section-old.md is not a substring of prompts/TOOLS.md; "
              "the file moved under the draft.  Re-extract before trusting any "
              "number here.")
        return 2
    o, n = ntok(old), ntok(new)
    fo, fn = ntok(tools), ntok(tools.replace(old, new, 1))
    print(f"section  old {o:>6}  new {n:>6}  delta {n - o:+d} tokens")
    print(f"TOOLS.md old {fo:>6}  new {fn:>6}  delta {fn - fo:+d} tokens")
    print(f"section as a share of TOOLS.md: {o/fo:.1%} -> {n/fn:.1%}")
    # the two reference points the brief named
    print(f"for scale: the AGENTS.md style block cost +214; the bootstrap is "
          f"sealed at 14,400 and the prefix aligns to 16,000")
    print(f"bytes     old {len(old):>6}  new {len(new):>6}  delta {len(new)-len(old):+d}")
    headroom(n - o)
    return 0


LOG = "/home/ryan/.local/state/hexapod/log/brain.log"


def headroom(delta: int) -> None:
    """Does the delta CROSS the seal?  That is the only question that costs.

    The aligner pads the bootstrap UP to a whole block and pads the prelude up
    to the next one (`context/assembly.py:750-800`), so a delta that fits in
    the padding costs NOTHING on the wire: it eats filler.  A delta that
    crosses the seal costs a whole BLOCK on every turn, for ever.  The raw
    counts are in the brain's own startup line -- two targeted greps, never a
    bulk read of a 454 MB log.
    """
    import re, subprocess
    def last(pat: str) -> str:
        out = subprocess.run(["grep", "-h", pat, LOG], capture_output=True,
                             text=True).stdout.strip().splitlines()
        return out[-1] if out else ""
    a = last("bootstrap sealed at")
    b = last("daily prelude for")
    if not a:
        print("\nheadroom: the alignment line is not in the log; not computed")
        return
    m = re.search(r"prefix (\d+) -> (\d+) tokens \(\+(\d+) padding\); "
                  r"bootstrap sealed at (\d+), the prelude owns the (\d+)", a)
    mp = re.search(r"prelude for \S+, (\d+) tokens", b) if b else None
    if not m:
        print("\nheadroom: the alignment line did not parse; not computed")
        return
    base, after, pad, seal, above = (int(x) for x in m.groups())
    prelude = int(mp.group(1)) if mp else 0
    block = above          # the prelude owns exactly one block above the seal
    boot = base - prelude - 1          # minus the "\n\n" join
    room = seal - boot
    print(f"\n  the live alignment line: {a.split('INFO')[0].strip()}")
    print(f"  base prefix {base} -> {after} (+{pad} padding), seal {seal}, "
          f"block {block}, prelude {prelude}")
    # THE LOAD-BEARING BOUND, and it needs no assumption about what the
    # counter includes: base = counter(bootstrap + "\n\n" + prelude) and the
    # count is monotone in the text, so t(bootstrap) <= base.  Headroom is
    # therefore AT LEAST seal - base.  The point estimate below subtracts the
    # prelude and is the weaker statement, printed as an estimate.
    floor = seal - base
    print(f"  headroom under the seal: AT LEAST {floor} tokens "
          f"(t(bootstrap) <= base = {base}); point estimate ~{seal - boot} "
          f"if the prelude's {prelude} is on the same scale")
    print(f"  after a {delta:+d} edit: at least {floor - delta} tokens still free")
    if delta < floor:
        print(f"  => the seal HOLDS at {seal} and the prefix stays {after}: this "
              f"edit costs 0 tokens on the wire.  It is paid out of the {pad} "
              f"tokens of filler the aligner is already sending.")
    else:
        print(f"  => THE EDIT MAY CROSS THE SEAL: if it does, the bootstrap goes "
              f"to the next block and every turn pays +{block} cached tokens "
              f"for ever.  Measure t(bootstrap) before landing it.")
    print(f"  scale check: the AGENTS.md style block measured +214 and this "
          f"line moved 13325 -> 13539 = +214, so a raw /tokenize delta and the "
          f"aligner's own counter agree token for token on a prompt-file edit.")


if __name__ == "__main__":
    sys.exit(main())
