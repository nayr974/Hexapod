#!/usr/bin/env python3
"""Task 92 A.2: the blind listening set for Ryan.

Thirty-six renders under opaque ids, plus one A/B/C file per clause so the
three can be heard back to back. THE KEY IS A SEPARATE FILE he opens after
listening -- nothing in a filename, in the combined file, or in this directory
says which setting is which.

The A/B/C order is SHUFFLED PER CLAUSE from a fixed seed, so it is reproducible
from the key but carries no pattern he could learn across twelve clauses.
"""
import hashlib, json, pathlib, random, struct, sys

OUT = pathlib.Path.home() / "bench-archive/92"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/92/gx10-2")
SR = 24000
GAP_S = 0.8
SEED = 92


def read_wav(p):
    b = p.read_bytes()
    return b[b.find(b"data") + 8:]


def write_wav(p, pcm):
    p.write_bytes(b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
                  struct.pack("<IHHIIHH", 16, 1, 1, SR, SR * 2, 2, 16) +
                  b"data" + struct.pack("<I", len(pcm)) + pcm)


def main():
    sel = json.loads((IDX / "selection.json").read_text())
    rng = random.Random(SEED)
    key = []
    blind = OUT / "listen"
    blind.mkdir(parents=True, exist_ok=True)
    gap = b"\x00\x00" * int(GAP_S * SR)
    for n, r in enumerate(sel, 1):
        settings = [4, 8, 16]
        rng.shuffle(settings)
        clause_id = f"c{n:02d}"
        parts, entry = [], {"clause": clause_id, "corpus_i": r["i"],
                            "chars": r["chars"],
                            "opening_class": r["opening_class"], "order": {}}
        for letter, cs in zip("ABC", settings):
            pcm = read_wav(OUT / f"raw-i{r['i']:02d}-cs{cs:02d}.wav")
            # an opaque id: nothing in it encodes the setting
            oid = hashlib.sha256(f"{SEED}:{clause_id}:{letter}".encode()).hexdigest()[:10]
            write_wav(blind / f"{clause_id}-{letter}-{oid}.wav", pcm)
            parts.append(pcm)
            entry["order"][letter] = {"chunk_size": cs, "opaque_id": oid}
        write_wav(blind / f"{clause_id}-ABC.wav", (gap).join(parts))
        key.append(entry)
        print(f"  {clause_id}  i{r['i']:02d} {r['chars']:3d}ch  "
              f"A={entry['order']['A']['chunk_size']:2d} "
              f"B={entry['order']['B']['chunk_size']:2d} "
              f"C={entry['order']['C']['chunk_size']:2d}")
    # the key, deliberately OUTSIDE the listening directory
    (OUT / "KEY-open-after-listening.json").write_text(
        json.dumps({"_header": ("The answer key for task 92's blind listening "
                                "set. OPEN THIS AFTER LISTENING, not before."),
                    "seed": SEED, "clauses": key}, indent=2) + "\n")
    # a sheet to write answers on, with no setting named
    lines = ["# Task 92 listening sheet",
             "",
             "For each clause, play <id>-ABC.wav (A, then B, then C, with a",
             "0.8 s gap between) or the three single files.",
             "",
             "1. Which sounds most natural?",
             "2. Is any audibly WORSE -- clicks, gaps, a pitch step or a seam",
             "   you can hear partway through? (Not: a difference in delivery.)",
             "",
             "| clause | most natural | any audibly worse | note |",
             "|---|---|---|---|"]
    for e in key:
        lines.append(f"| {e['clause']} |  |  |  |")
    (OUT / "SHEET.md").write_text("\n".join(lines) + "\n")
    print(f"\n  {len(key)*3} blind wavs + {len(key)} A/B/C files in {blind}")
    print(f"  key:   {OUT/'KEY-open-after-listening.json'}")
    print(f"  sheet: {OUT/'SHEET.md'}")
    # the key is ALSO copied into bench/ so the result is reproducible from the
    # repo, but it is written last and named so it is not opened by accident.
    (IDX / "A2-key.json").write_text(json.dumps(key, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
