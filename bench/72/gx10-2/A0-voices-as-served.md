# Task 72 A.0 — chunk_size as served, 2026-09-23T08:2x-08:3xZ

    file    /home/ryan/repos/Hexapod/deploy/tts-qwen3-vc/voices.json
            (the container mounts this path at /config/voices.json, rw, unit:390)
    sha256  2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef
    mtime   2026-09-06 21:32:28 -0700
    voice   ref_voice
    chunk_size  8
    seed        1234

**8, as the brief expected.** `voice_cfg.get("chunk_size", 12)` at
`openai_server.py:382` therefore returns 8: about 0.67 s of audio per chunk at
the 12.5 Hz codec, not the 1 s my results 71 note claimed. `bench/71/gx10-2/
FINDINGS.md` corrected with a dated section at d6d52f38; the error was that I
read the DEFAULT in the code and wrote a claim about a FILE I had listed but
never opened.

No `POST /voice-seed` has rewritten it: the mtime is the committed file's, and
the repo copy and the live copy are the same inode — there is only one file.

## The `Hot-reloaded` line does not exist, and cannot appear when B.1 asks for it

There is **no** `Hot-reloaded` line in the service log and there never has been:
0 matches in 9,669 lines. That is not a fault. `last_voices_mtime` is seeded from
the file at startup (`openai_server.py:583`) and the file has not been modified
since 2026-09-06, so the reload branch has never fired.

More important for Part B: the reload check is inside **`resolve_voice()`**
(`openai_server.py:258-273`), which runs **per request**:

```python
def resolve_voice(voice_name: str) -> dict:
    global voices, last_voices_mtime
    ...
    if voices_file_path and os.path.exists(voices_file_path):
        current_mtime = os.path.getmtime(voices_file_path)
        if current_mtime > last_voices_mtime:
            voices = json.load(open(voices_file_path))
            last_voices_mtime = current_mtime
            logger.info("Hot-reloaded %d voices from %s", len(voices), voices_file_path)
```

So B.1's instruction to "confirm the `Hot-reloaded` line before each arm" cannot
be satisfied as written: the line can only appear **on the first request of the
arm**, not before it. That request is still a valid arm row, because
`resolve_voice` runs before generation and the new `chunk_size` is in force for
it. The confirmation will be quoted from arm request 1 of each arm, and the
difference is recorded here rather than silently reinterpreted.


---

## Stamp correction, 2026-09-23T08:35Z

The first version of this file and the unit header both wrote **01:31Z / 01:33Z**
for the units-install incident and its repair. Those are **Pacific local**
(`date` reports `-0700`), not UTC. The true stamps are **08:31:05Z** and
**08:33:00Z**; `date -u` on this box read `2026-09-23T08:35:25Z` in the same call
that made this correction.

Caught by the planning session, from the fact that my "01:3xZ" arrived minutes
apart from their 08:3xZ. It is the same error this task has produced twice
already in another form: a figure correct about what it measured (the wall clock)
and wrong about what I labelled it (a `Z` it had not earned). A bare `Z` is only
ever this box's own `date -u`, taken in the same call as the sentence it stamps.
