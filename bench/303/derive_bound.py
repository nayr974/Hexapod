#!/usr/bin/env python3
"""Brief 303 step 2: what `MAX_NO_ONSET_CLIP_S` can and cannot be set from.

THE ROWS ARE gx10-1's AND THIS BOX HAS NO STORE. gx10-2 has no `hexapod.db`
and must never have one, so the population is read from the material results
301 landed: `bench/301/301-reads.txt`, the output of `bench/301/read.sh
marks`, whose query is printed below verbatim and is the one that produced it.

THE QUESTION THE CONSTANT ANSWERS is "how long can a real utterance be that
the VAD never opened on". The population that measures THAT directly is
printed first and it is n=2, both at the 60 s cap -- so their speech length is
not recoverable from the row and the constant cannot be set from them. What is
printed second is the only measured clip-length distribution the row fields
carry: the real-speech clips the ONSET trim bounded. The constant is a margin
over that maximum, which is what results 303 section 2 says it rests on.

Usage: python3 bench/303/derive_bound.py
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "bench/301/301-reads.txt"

QUERY = """\
SELECT ts,
  json_extract(json,'$.second_pass_clip_s')    AS clip_s,
  json_extract(json,'$.second_pass_lead_s')    AS lead_s,
  json_extract(json,'$.second_pass_truncated') AS trunc,
  json_extract(json,'$.streaming_chars')       AS str_ch,
  json_extract(json,'$.second_pass_chars')     AS sp_ch,
  json_extract(json,'$.texts_differ')          AS diff,
  json_extract(json,'$.stt_source')            AS src,
  json_extract(json,'$.mic.seconds')           AS mic_s
 FROM ledger WHERE source='gateway'
   AND json_extract(json,'$.event')='turn_marks'
   AND json_extract(json,'$.reason')='final'
   AND json_type(json,'$.second_pass_clip_s') IS NOT NULL
 ORDER BY ts;"""

CONTROL = """\
SELECT COALESCE(json_type(json,'$.second_pass_clip_s'),'(key absent)') AS t,
       COUNT(*) AS n
 FROM ledger WHERE source='gateway'
   AND json_extract(json,'$.event')='turn_marks'
 GROUP BY t ORDER BY n DESC;"""

ROW = re.compile(
    r"^(?P<ts>20\d\d-\d\d-\d\dT[\d:.]+Z)\s+(?P<clip_s>[\d.]+)\s+"
    r"(?P<lead_s>[\d.]+)\s+(?P<trunc>\d)\s+(?P<str_ch>\d+)\s+")


def rows() -> list[dict]:
    out = []
    for line in SOURCE.read_text().splitlines():
        m = ROW.match(line.strip())
        if m:
            out.append({"ts": m["ts"], "clip_s": float(m["clip_s"]),
                        "lead_s": float(m["lead_s"]), "trunc": int(m["trunc"]),
                        "str_ch": int(m["str_ch"])})
    return out


def main() -> int:
    data = rows()
    print("SOURCE:", SOURCE.relative_to(REPO), "-- `bench/301/read.sh marks`")
    print()
    print("THE QUERY THAT PRODUCED THE POPULATION (gx10-1's store, read-only):")
    print(QUERY)
    print()
    print("ITS ALL-TIME CONTROL (so the denominator is not a guess):")
    print(CONTROL)
    print("  -> real 16, null 16, key absent 13715. The 297 fields landed on")
    print("     2026-10-29, so 16 IS the whole population, not a window of it.")
    print()
    print(f"n parsed from the table: {len(data)}")
    assert len(data) == 16, len(data)
    print()

    #: NO ONSET: the trim never ran, so `truncated` survives (`mark_onset`
    #: clears it, results 297). `trunc=1` with `lead_s` 0.0 is the signature.
    no_onset = [r for r in data if r["trunc"] == 1 and r["lead_s"] == 0.0]
    real_no_onset = [r for r in no_onset if r["str_ch"] > 0]
    print("1. THE POPULATION THAT WOULD SIZE THE CONSTANT DIRECTLY")
    print("   real speech (streaming_chars > 0) with NO onset:")
    print(f"   n = {len(real_no_onset)}")
    for r in real_no_onset:
        print(f"     {r['ts']}  clip_s={r['clip_s']}  str_ch={r['str_ch']}"
              f"  truncated={r['trunc']}")
    at_cap = [r for r in real_no_onset if r["clip_s"] >= 60.0]
    print(f"   at the 60 s cap: {len(at_cap)} of {len(real_no_onset)}")
    print("   -> EVERY ONE IS AT THE CAP, so the clip length is the CAP and")
    print("      not the utterance. n is 2 and the rows are uninformative:")
    print("      THE CONSTANT CANNOT BE SET FROM THIS POPULATION.")
    print()

    #: ONSET: the trim ran. `lead_s > 0` is unambiguous; `lead_s == 0.0` with
    #: `trunc == 0` is "the onset marked and found nothing in front of it",
    #: which is also an onset-bounded clip.
    onset = [r for r in data if r["lead_s"] > 0.0
             or (r["lead_s"] == 0.0 and r["trunc"] == 0)]
    real_onset = [r for r in onset if r["str_ch"] > 0]
    lengths = sorted(r["clip_s"] for r in real_onset)
    print("2. THE ONLY MEASURED CLIP-LENGTH DISTRIBUTION THE ROWS CARRY")
    print("   real speech (streaming_chars > 0) with an onset-bounded clip:")
    print(f"   n = {len(real_onset)}")
    print(f"   clip_s: min {lengths[0]}  median {lengths[len(lengths)//2]}"
          f"  max {lengths[-1]}")
    print(f"   lengths: {lengths}")
    print(f"   each INCLUDES ONSET_PRE_ROLL_S 0.5, so the longest utterance")
    print(f"   body measured here is {lengths[-1] - 0.5:.3f} s.")
    print()

    #: The one row with no streaming text at all: the phantom.
    phantom = [r for r in data if r["str_ch"] == 0]
    print("   CAVEAT, AND IT IS THE REASON THIS LANDING ADDS A FIELD:")
    print("   `lead_s` 0.0 with `trunc` 0 is AMBIGUOUS on today's rows -- it")
    print("   is both 'the onset marked and found nothing in front' and 'no")
    print("   onset ever marked and the cap never bit'. The fixture row")
    print("   below is the second and this classifier would read it as the")
    print("   first; it is excluded here only because `str_ch` is 0. Two of")
    print("   population 2's 13 rows carry that signature. After this")
    print("   landing `second_pass_bound` answers it directly and the")
    print("   after-read needs no inference at all.")
    print()
    print("3. THE FIXTURE, FOR COMPLETENESS")
    for r in phantom:
        print(f"   {r['ts']}  clip_s={r['clip_s']}  lead_s={r['lead_s']}"
              f"  trunc={r['trunc']}  str_ch={r['str_ch']}")
    print()
    print("VERDICT: MAX_NO_ONSET_CLIP_S = 10.0 s is a MARGIN -- 3x the")
    print(f"maximum of population 2 ({lengths[-1]} s) -- and NOT a measured")
    print("bound, because population 1 is n=2 and at the cap. The cost is")
    print("named in the constant's own comment and in results 303 section 2:")
    print("an utterance longer than 10 s that the VAD never opened on would")
    print("be clipped at the head, and MAX_BUFFER_S's note puts his longest")
    print("recorded turn at 35.3 s of audio. The case is narrowed, not")
    print("argued away: the bound applies only where the VAD was OBSERVED to")
    print("run and never opened (BOUND_NO_ONSET); a build that scored no")
    print("frame at all takes BOUND_UNCLASSIFIED and is not bounded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
