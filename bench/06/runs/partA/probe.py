#!/usr/bin/env python3
"""Task 06 Part A step 1: the task 05 utilisation probe, repeated on the
fp16-codec recipe.

Same shape as the task 05 probe recorded in `bench/05/runs/fish-util/README.md`:
ONE synthesis of manifest item **06** (45 words, the longest neutral item),
through `bench/05/adapters/fish_omni.py` **unmodified**, streamed, with an
`nvidia-smi` sampler running beside it. Nothing here is tuned; the adapter,
the reference clip and the request shape are task 05's.

    python3 bench/06/runs/partA/probe.py --label 1hz  --out .../synth-1hz.jsonl
    python3 bench/06/runs/partA/probe.py --label 200ms --out .../synth-200ms.jsonl

RTF is computed exactly as the task 05 probe computed it (its
`synth-1hz.jsonl` reproduces to 3 dp):

    audio_s   = pcm_bytes / 2 / native_rate
    rtf_gen   = (last_audio_s - ttfa_s) / audio_s     # generation only
    rtf_total = last_audio_s / audio_s                # from `sent`

Chunk sizes are recorded too, so granularity is a number and not an assumption.
"""
import argparse, csv, json, os, sys, time

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "bench", "05"))
from adapters import fish_omni  # noqa: E402  (task 05's adapter, unmodified)

MANIFEST = os.path.join(REPO, "bench", "05", "text", "manifest.tsv")


def item(iid):
    with open(MANIFEST, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r["id"] == iid:
                return r
    raise SystemExit("no item %s" % iid)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default="06")
    ap.add_argument("--label", default="1hz")
    ap.add_argument("--out", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8010")
    ap.add_argument("--warm", type=int, default=0,
                    help="extra warm syntheses before the measured one")
    args = ap.parse_args()

    row = item(args.id)
    text = row["text_tagged"]

    a = fish_omni.FishOmniAdapter(url=args.url)
    t0 = time.monotonic()
    info = a.load()                      # voice upload + rate probe + warm-up
    load_s = time.monotonic() - t0

    events = []
    events.append({"event": "load", "label": args.label, "load_s": round(load_s, 3),
                   "native_rate": a.native_rate,
                   "served_models": info.get("served_models"),
                   "iso": time.strftime("%Y-%m-%dT%H:%M:%S%z")})

    # the adapter is fed one "sentence" -- the whole item, as tts_feed does
    # when the item is one send; the manifest item is two sentences, so feed
    # it the way tts_feed's sentence splitter would: the whole tagged text in
    # one final piece, which is what the task 05 probe did (50 chunks, one
    # request).
    def synth(label, record=True):
        a.open({"id": row["id"], "slug": row["slug"]})
        mapped = a.map_text(text, row)
        sent = time.monotonic()
        a.feed_text(mapped, True)
        if record:
            events.append({"event": "sent", "iso": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                           "mono": 0.0, "label": label, "id": row["id"],
                           "words": int(row["words"]), "chars": len(mapped)})
        first = last = None
        nbytes = 0
        sizes = []
        arrivals = []
        done = False
        deadline = sent + 600
        while not done and time.monotonic() < deadline:
            for e in a.events():
                t = e.get("wall_s")
                if e["type"] == "audio":
                    if first is None:
                        first = t
                    last = t
                    nbytes += len(e["pcm"])
                    sizes.append(len(e["pcm"]))
                    arrivals.append(round(t - sent, 4))
                elif e["type"] == "done":
                    done = True
            if not done:
                time.sleep(0.002)
        audio_s = nbytes / 2.0 / a.native_rate
        ttfa = first - sent
        last_s = last - sent
        rec = {"event": "done", "label": label, "chunks": len(sizes),
               "pcm_bytes": nbytes, "audio_s": round(audio_s, 3),
               "ttfa_s": round(ttfa, 3), "last_audio_s": round(last_s, 3),
               "rtf_gen": round((last_s - ttfa) / audio_s, 3),
               "rtf_total": round(last_s / audio_s, 3),
               "chunk_bytes_min": min(sizes), "chunk_bytes_max": max(sizes),
               "chunk_bytes_p50": sorted(sizes)[len(sizes) // 2],
               "chunk_ms_p50": round(sorted(sizes)[len(sizes) // 2]
                                     / 2.0 / a.native_rate * 1000, 1),
               "first_chunk_bytes": sizes[0],
               "first_chunk_ms": round(sizes[0] / 2.0 / a.native_rate * 1000, 1),
               "chunk_sizes": sizes,
               "chunk_arrival_s": arrivals,
               "iso": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        if record:
            events.append(rec)
        a.close()
        return rec

    for _ in range(args.warm):
        synth("warm", record=False)
    rec = synth(args.label)

    a.shutdown()
    with open(args.out, "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k != "chunk_sizes"},
                     indent=2))


if __name__ == "__main__":
    main()
