# Task 53 -- clip spend ledger

gx10-1, 2026-09-20. One row per clip. The question this file answers, and the
only question it answers, is: **is this clip cold on that engine?**

## Why this is a ledger and not a probe

Multimodal-cache warmth cannot be looked up. The engine will not tell you whether
it has a clip cached; the only way to ask is to send the clip, and **sending it is
exactly what makes it warm.** The check consumes the thing it checks. A clip is
therefore cold precisely once, and any measurement that needs a cold clip gets one
shot at it.

So warmth is not measured backwards from the engine. It is **tracked forwards from
what was spent**: every request that carries a clip burns that clip on that engine,
and this file is the record of those burns. gx10-2 lost a measurement to this and
then found it could not replace the clip either, because the frame archive
(`~/bench-archive/31/34-c3-enter-dwell-leave`) is on gx10-1 and cannot leave it --
their words: *"my reserve is a request, not a build call."* That is the second half
of the same problem: the clips are both destructible and non-renewable from their
side, so the ledger is the only inventory either box has.

## The maintenance rule

**A row is marked spent when a request is sent, by whoever sends it -- not
afterwards from memory.** Mark the row, then send. A spend reconstructed later is
a guess, and a wrong guess here does not look wrong: it looks like a cold number.
If you send a clip that is not in this file, add the row in the same motion.

Two engines, two columns, because **a clip cold on one is not cold on the other**.

* **Tier A** -- gx10-1, `127.0.0.1:18300`, container `qwen38-flash`, model
  `qwen3.8-flash-next`. Spend = a `video_url` base64-mp4 request through the pixel
  front end.
* **Tier B** -- gx10-2, `192.168.200.2:8004`. Same rule.

`SPENT` = the record shows the bytes went to that engine and it answered.
`UNSPENT` = no request in the record carried these bytes to that engine. `UNSPENT`
is an argument from the record of what was sent, never a probe result -- see the
caveats at the end for what that is and is not worth.

Every clip here is the production shape: `perception.sev.build_clip(fps=2.0,
max_edge=960)` over the greedy window picker of
`bench/50/gx10-1/partD/lib50d.py::clip_at`, 960x540. At **8 frames** that lands on
grid `[[4,34,60]]` = 2040 merged patches = 2072 video tokens, the shape every
number in results 53 was taken at; the 5-frame rows of section 3 are a different
shape (1,778 prompt tokens, per `partH.py`) and are not comparable with them.
Offsets are seconds into
the archive; the clip at an offset is fully determined by (offset, frame count),
so the same offset rebuilt is the same bytes -- verified below on 34 clips.

## 1. Built 2026-09-20, staged, not yet sent to anything

Dimensions and frame count of every one of these were **verified from the written
file** by two independent readers (a cv2 decode loop and a raw mp4 atom parse of
`tkhd`/`stsz`/`stts`), not taken from the builder's arguments. All eighteen: 8
decoded frames, every frame 960x540, 2.0 fps, container agreeing with the decoder.

Staged at `/var/tmp/t53-clips/` (gx10-2's twelve) and
`/var/tmp/t53-clips-gx10-1/` (gx10-1's six), each with a `MANIFEST.sha256`
verified by `sha256sum -c`. They are **not** under `bench/`.

| offset s | frames | sha256 | bytes | w x h | set | Tier A (gx10-1) | Tier B (gx10-2) | note |
|---:|---:|---|---:|---|---|---|---|---|
| 4 | 8 | `5459b8b11c51086571bc5106284d04ad5d8dd702de93197b9b9b3bbc496f1a98` | 335954 | 960x540 | gx10-2 set A | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:44:36.530Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 12 | 8 | `a1cd6141f20ec3ab34b745bcd1ca7356792cb9948709d8ef8fea8547b7e3bbbe` | 492876 | 960x540 | gx10-2 set A | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:44:44.734Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 20 | 8 | `6df61fece805122db0e5c1d190e9b6075537de8380960368ad7be1e642360e6a` | 418032 | 960x540 | gx10-2 set A | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:44:55.462Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 28 | 8 | `90fd00c1c8e91857010b0e8bd83fc49f788c8319c29752ce27c08208e2b5cdcd` | 465234 | 960x540 | gx10-2 set A | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:45:05.242Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 36 | 8 | `8b32aff2cf58a5b8c884ef4b3bb6d95c4f99d4713440cf46f99c3bed8fe647d1` | 251217 | 960x540 | gx10-2 set A | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:45:12.938Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 44 | 8 | `05c1dca95c49e6c5316bd821272d42e253bf6a9b85e9f874b30231065e2f0d12` | 209472 | 960x540 | gx10-2 set A | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:45:22.260Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 52 | 8 | `77076aa346f462947417e4d9eaaa3c0c6170878f5c1f3c6a5f19d6766d38b333` | 241047 | 960x540 | gx10-2 reserve | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:47:50.841Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 60 | 8 | `99cb0e273e2c3281787b809f7c26c246d375f1fdfce5072851cc2602e568c6d4` | 278026 | 960x540 | gx10-2 reserve | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:48:02.600Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 68 | 8 | `c93f07a700702579998c37cf0b751ea3fb4ac0ed0b8d0affece1c28979ac9b21` | 368461 | 960x540 | gx10-2 reserve | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:48:12.008Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 76 | 8 | `d5e22dabfdc6ee4d7c1388860b21d31f3fea288f16dde205113ec17ef6bfb98d` | 318869 | 960x540 | gx10-2 reserve | **SPENT** | UNSPENT | **54 D.3 abort arm, 2026-09-20T21:49:18.652Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 84 | 8 | `f49d969836721f124293b8fe5a74f3f295bcea4f9551db5196c70f7c9cc434eb` | 376803 | 960x540 | gx10-2 reserve | UNSPENT | UNSPENT |  |
| 92 | 8 | `ee50692dc5b8a738f128596b222a810a6c4c6a99923855c36c298a2ad9767b8f` | 386415 | 960x540 | gx10-2 reserve | UNSPENT | UNSPENT |  |
| 54 | 8 | `8ef87ab91f8da5657c0b78c6e0e53d2ad407f546c60cc7d3b8199b10d1e9a7a0` | 250092 | 960x540 | gx10-1 reserve | **SPENT** | **SPENT** | task 50 D arm (8), 2026-09-19, unaborted, HTTP 200; 53 F.3 step (3) collision arm, 2026-09-20, pixel front end once each; also sent once each as `video_embeds` in the same arm; **54 Part D abort test, 2026-09-20T21:25:36.243Z sent / 21:25:38.318Z ABORTED mid-generation (3 tokens in), pixel front end once** (`bench/54/gx10-1/D-abort/abortD.py`) -- marked before the send, per the rule at the head of this file **54 D.3 abort arm, 2026-09-20T21:43:47.339Z, pixel front end once, ABORTED mid-prefill by SEV's own watcher** (`bench/54/gx10-1/D3/collide54.py`) -- marked before the send |
| 62 | 8 | `1cbe885064e6c4e6b75843f33cb7d20d7b5a0353dd2c13b7a981237f0b3a5468` | 269253 | 960x540 | gx10-1 reserve | **SPENT** | **SPENT** | task 50 D arm (8), 2026-09-19, unaborted, HTTP 200; 53 F.3 step (3) collision arm, 2026-09-20, pixel front end once each; also sent once each as `video_embeds` in the same arm |
| 70 | 8 | `44f2f400678588c8e8f972ca503d6101e85b4c6a94f8ed8429168deab2c6633b` | 346563 | 960x540 | gx10-1 reserve | **SPENT** | **SPENT** | task 50 D arm (8), 2026-09-19, unaborted, HTTP 200; 53 F.3 step (3) collision arm, 2026-09-20, pixel front end once each; also sent once each as `video_embeds` in the same arm |
| 78 | 8 | `0b753fb9a76a0110ed2b3d95a413bc4ba84d67c405fccb4caae9e96c996de88d` | 370643 | 960x540 | gx10-1 reserve | **SPENT** | **SPENT** | task 50 D arm (8), 2026-09-19, unaborted, HTTP 200; 53 F.3 step (3) collision arm, 2026-09-20, pixel front end once each; also sent once each as `video_embeds` in the same arm |
| 86 | 8 | `1a02dc7a9af7d3a8925f2c8788d48ee8e04c2ee7f2c8ee54513595baf35a49b4` | 306117 | 960x540 | gx10-1 reserve | **SPENT** | UNSPENT | 53 F.3 step (3) collision arm, 2026-09-20, pixel front end once each; also sent once each as `video_embeds` in the same arm |
| 94 | 8 | `ed135fbc054645e7c5a412fb46d30a29c820e41e1415ec6d5a4b7bbcd4d6e1bc` | 352429 | 960x540 | gx10-1 reserve | **SPENT** | UNSPENT | 53 F.3 step (3) collision arm, 2026-09-20, pixel front end once each; also sent once each as `video_embeds` in the same arm |

**The four marked rows are the allocation's one real collision.** The gx10-1
reserve is for Tier A and on Tier A all six are cold. But 54, 62, 70 and 78 were
already sent to **Tier B** by task 50 Part D arm (8)
(`bench/50/gx10-1/partD/p8_control.py`, `clip_offsets_s` = 6,14,22,30,38,46,54,62,
70,78), unaborted, HTTP 200, whole response read -- `p8_control.json` rows k=6..9.
Same builder, same offsets, same frame count, therefore the same bytes. If the
gx10-1 reserve is ever handed to gx10-2, only **86 and 94** are cold there.

**[2026-09-20, task 53 F.3 step (3): all six are now SPENT on Tier A.** The
sentence above -- "on Tier A all six are cold" -- was true when it was written
and is not now. Each of the six went once to `127.0.0.1:18300` through the
**pixel** front end as a `video_url` data-URI mp4, and once as a dict-form
`video_embeds` part built from gx10-2's tower, in the counterbalanced order of
`bench/53/gx10-1/F3/collide.py` (clips 54/70/86 pixels-first, 62/78/94
embeds-first). **These rows were marked before the run, not after it.** The
embeds send is recorded here for completeness; by the Tier A definition at the
head of this file it is the pixel send that spends the clip. Raw:
`bench/53/gx10-1/F3/F3-raw.json`.]**

**[2026-09-20, task 54 D.3 (`bench/54/gx10-1/D3/`): TEN of the twelve above are
now SPENT on Tier A.** Offsets **4, 12, 20, 28, 36, 44, 52, 60, 68 and 76** each
went once to `127.0.0.1:18300` through the **pixel** front end as a `video_url`
data-URI mp4, as SEV's own `TierAClient` sends it, and each was **aborted
mid-prefill** by SEV's own watcher about 300 ms after send completion. **Every
row was marked by the harness in the same motion as the send, before the bytes
left** (`collide54.py::mark_spent`, which refuses a row that does not read
UNSPENT). The abort does not un-spend a clip: the engine's own
`mm_cache_queries` moved by 1 on every one of them, so the clip reached
multimodal preprocessing. **Offsets 84 and 92 are the only two left cold on
Tier A**, and all twelve remain UNSPENT on Tier B. The hold arm of the same run
sent nothing and spent nothing: it re-used the clip its paired abort trial had
already spent, and `mm_cache_queries` read 0 on every hold row, which is the
witness. Raw: `bench/54/gx10-1/D3/D3-READ.md`.]**

## 2. Spent on Tier A -- the twelve

| offset s | frames | sha256 | bytes | w x h | set | Tier A (gx10-1) | Tier B (gx10-2) | note |
|---:|---:|---|---:|---|---|---|---|---|
| 2 | 8 | `b827cc9702df7dcb626fe95e3b3ce8d52355af83873b361f0e01a266c4f2962a` | 336551 | 960x540 | task 50 scene set, f8 | **SPENT** 53 C.4 arm A | **SPENT** 50 D arm (7) | also `render-xfer-MANIFEST.sha256` as scene-1-f8 |
| 10 | 8 | `2a6e43aece0bb33bde84f47f42e5e8d9e437b3353ff8bbbcd114675c2f0dcc71` | 441491 | 960x540 | task 50 scene set, f8 | **SPENT** 53 C.4 arm A | **SPENT** 50 D arm (7) | also `render-xfer-MANIFEST.sha256` as scene-2-f8 |
| 18 | 8 | `38b6f97ad8f8c2c9be86c62fa6d615ab0eb2f9e33aa6e2bb5027843e8c14b7ad` | 375575 | 960x540 | task 50 scene set, f8 | **SPENT** 53 C.4 arm A | **SPENT** 50 D arm (7) | also `render-xfer-MANIFEST.sha256` as scene-3-f8 |
| 26 | 8 | `3ba61fd41bbd7dc1b0d5cc0cc038b60b3ae08e244c9d79d345ef1b23574e8fca` | 573826 | 960x540 | task 50 scene set, f8 | **SPENT** 53 C.4 arm A | **SPENT** 50 D arm (7) | also `render-xfer-MANIFEST.sha256` as scene-4-f8 |
| 34 | 8 | `f044704ca9440ad18c6048bde64abe75b9d10a9dab1905ca80ed65f4660c0148` | 369920 | 960x540 | task 50 scene set, f8 | **SPENT** 53 C.4 arm A | **SPENT** 50 D arm (7) | also `render-xfer-MANIFEST.sha256` as scene-5-f8 |
| 42 | 8 | `e125cd5a0624100c6c096f0ca8f3cf1d6932b3f4cd9c07e58cc0ced70a7d4ac8` | 216579 | 960x540 | task 50 scene set, f8 | **SPENT** 53 C.4 arm A | **SPENT** 50 D arm (7) | also `render-xfer-MANIFEST.sha256` as scene-6-f8 |
| 50 | 8 | `896f77337667edf173bffd77ed30203f4d18fa62f3f82c9aa6bc0df6c74393df` | 261281 | 960x540 | C.4 dual-instrument six | **SPENT** 53 C.4 dual | **SPENT** 50 D arm (7) |  |
| 58 | 8 | `39cb9067d048431406edf02b1b3bf56928393214449d03efe44e4e63505329df` | 222636 | 960x540 | C.4 dual-instrument six | **SPENT** 53 C.4 dual | **SPENT** 50 D arm (7) |  |
| 66 | 8 | `caa446cadffdb312cc180ceb974806b4955575be448684c329167e509d37ce0a` | 356550 | 960x540 | C.4 dual-instrument six | **SPENT** 53 C.4 dual | **SPENT** 50 D arm (7) |  |
| 74 | 8 | `8e07647be509e3c30bb0c3104cf946f7390d4781ba92a4248fa6f0bfdf76cf19` | 266284 | 960x540 | C.4 dual-instrument six | **SPENT** 53 C.4 dual | **SPENT** 50 D arm (7) |  |
| 82 | 8 | `87e8f93e62b5fcc80f9545f34675b248b0c9e537f2a9ab25c638497c3854e25b` | 402249 | 960x540 | C.4 dual-instrument six | **SPENT** 53 C.4 dual | UNSPENT |  |
| 90 | 8 | `d4f69079d285b5071b5be14a30941bed5bafb42cb6e3c2f3a6e6fa2795e7f5f9` | 412420 | 960x540 | C.4 dual-instrument six | **SPENT** 53 C.4 dual | UNSPENT |  |

Tier A spend confirmed from the record, not from instruction:
`bench/53/gx10-1/C4/clips.json` (the six f8 of the kept arm, 10:45-10:50Z) and
`bench/53/gx10-1/C4/C4-dual.json` (offsets 50,58,66,74,82,90). All twelve digests
were reproduced here by rebuilding from the archive, and match.

Tier B spend for offsets 2..74 is task 50 Part D arm (7)
(`p7_abort_mid.py`, `clip_offsets_s` = 2,10,...,74): every one returned **HTTP 200**
with ~3.4 KB of response read before the client shut the socket at 1.00 s. The
read was aborted; the send was not. The engine received and answered the clip, so
it is spent. (Whether Tier B finished the decode is not visible from gx10-1 --
that arm's own caveat -- but coldness was lost either way at the front end.)

## 3. The task 50 render set -- the six f5

The five-frame clips of the same six scenes. Their digests are in
`bench/50/gx10-1/render-xfer-MANIFEST.sha256`; all six were rebuilt here and
reproduce it exactly. They are a **different clip from the f8 at the same offset**
-- different bytes, different cache entry.

*On a count in the record:* the manifest holds **six** f8 and **six** f5, twelve
mp4s in all (`clips/scene-{1..6}-{f5,f8}.mp4`), not five of either. All twelve
digests were reproduced here. The six f8 are the same six clips as the first six
rows of section 2, so they are recorded there rather than repeated here.

| offset s | frames | sha256 | bytes | w x h | set | Tier A (gx10-1) | Tier B (gx10-2) | note |
|---:|---:|---|---:|---|---|---|---|---|
| 2 | 5 | `73bbd78b4d76d3631a2fe68908acf2a26683b192feadafa84a7bb70b448d9bdc` | 219309 | 960x540 | task 50 scene set, f5 (scene-1-f5) | UNSPENT | UNSPENT -- see caveat |  |
| 10 | 5 | `909959c6fe960723f7c9f7fa679916784e1d9f9030983cf5e37c2289ddfd03eb` | 249174 | 960x540 | task 50 scene set, f5 (scene-2-f5) | **SPENT** | UNSPENT -- see caveat | 50 C `abortC5.py` arm=hold, UNABORTED, first_frame_t 10.000067 |
| 18 | 5 | `8d96b4b4c814d71f04399bf00bd7af079d821b52aa6677bae5ad7958021344a4` | 243412 | 960x540 | task 50 scene set, f5 (scene-3-f5) | **SPENT** | UNSPENT -- see caveat | 50 C `framesC.py` nf=5 start 17.900, in the kept `framesC.json` |
| 26 | 5 | `df1e1443b082f7eb9756faa637dd7f1a9550dc4d03c7a41cf5b9ef6d336ceee8` | 330219 | 960x540 | task 50 scene set, f5 (scene-4-f5) | UNSPENT | UNSPENT -- see caveat |  |
| 34 | 5 | `86e99edb2334725a439aa3b6af8b679cd9bf1dd551834e88bd8ea6170f41fdb1` | 265010 | 960x540 | task 50 scene set, f5 (scene-5-f5) | UNSPENT | UNSPENT -- see caveat |  |
| 42 | 5 | `a8b5f1a4215e444a0322c826968acbc1c8ec82b2670e7b3630d8f98063eb09d5` | 141016 | 960x540 | task 50 scene set, f5 (scene-6-f5) | UNSPENT | UNSPENT -- see caveat |  |

**The f5 caveat, in gx10-2's terms and no stronger.** gx10-2 states that their six
f5 clips have never been sent to Tier B: every request in B, C.1, C.3, C.4 and C.5
used f8, and task 50's renders went to a **render container**, not to the engine.
**That claim rests on their record of what they sent, not on a measurement** --
nothing has looked inside Tier B's cache, and nothing can without spending the
clip. So the Tier B column for these six reads *"no request in the record carried
them"*, which is weaker than *"they are cold"*. If a measurement depends on their
coldness, that dependency should be stated, because the only thing standing behind
it is a log.

**And on Tier A the equivalent claim is already false for two of the six.**
Reconstructing all 123 Tier A pixel-path windows named in bench/50 Part B and Part
C and hashing them shows scene-2-f5 is byte-identical to a clip `abortC5.py` sent
unaborted on 2026-09-19, and scene-3-f5 to a `framesC.py` nf=5 window (start
17.900). Neither was found by reading intent; both were found by rebuilding what
the record says was sent and comparing digests. That is the standard the rest of
this ledger is held to.

## 4. Other clips the record shows spent, not built or staged here

Rebuilt only to hash them for the novelty check below; no file was written.
Dimensions are the builder's, not file-verified, because no file exists.

| offset s | frames | sha256 | bytes | w x h | set | Tier A (gx10-1) | Tier B (gx10-2) | note |
|---:|---:|---|---:|---|---|---|---|---|
| 0 | 8 | `2186d30b5ea410bf6bf759c951b7b951bc3f276796ae4b7ce42c9eb2cf3b9096` | 338260 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 8 | 8 | `cb62a5f6a452b58080346e6369fe44333c8f80a988747cc4867c9b62ea582dd8` | 395979 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 16 | 8 | `f1a4de985ef4f1b8af5846b175c9ee0d6e4e4e6fe22ce4455277663f01144203` | 431988 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 24 | 8 | `9753f2f75125f1fd5d600de8ab04f2a655ae00bef616a5b09791bee0c10e098b` | 535620 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 32 | 8 | `fb9166fd3cc375d1a5b7a76f2bafed0639dbfafd732d529deb5da3217a10adbf` | 456881 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 40 | 8 | `47fbf2ddeb26596ac8f59347d13e95b75d5c85614549ed85161979546aded59f` | 230650 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 48 | 8 | `c2634e03784803da0321c4f7961bd67f64ddc4365753960c2c4742245684e629` | 232563 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 56 | 8 | `9703e0e9d6a50dff91ccdbe8b1cef80a4f4d2240ffb9d5a00c7d020bb28949ca` | 235003 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 64 | 8 | `892d42a85e53fdbf054cca56070171e88b441db208ac0f39edae3b96ddbff04a` | 311907 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 72 | 8 | `727b35fcc5ac97d7d6d6625972583db0b562809164de74eeba2d0d48f5f34985` | 294547 | 960x540 | task 50 D arm (1) ten | **SPENT** 50 D `p1_clips.py` | **SPENT** 50 D, six arms |  |
| 6 | 8 | `7fc7a9ddd17aa396efb4bbfdce060dfdeb883b4e76883ec9d0b7becdcc407d91` | 358282 | 960x540 | task 50 D arm (8) control ten | **SPENT** | **SPENT** 50 D arm (8), unaborted | 53 F.2 step (2), 2026-09-20 11:17-11:18Z, pixel front end once and `video_embeds` once (`bench/53/gx10-1/F2/F2-raw.json`); also 50 D arm (8) on Tier B |
| 14 | 8 | `5e4296bdc3460aaa7f094a5431de935f8e08fb9730af333a4fbb2c0e567edf45` | 521003 | 960x540 | task 50 D arm (8) control ten | **SPENT** | **SPENT** 50 D arm (8), unaborted | 53 F.2 step (2), 2026-09-20 11:17-11:18Z, pixel front end once and `video_embeds` once (`bench/53/gx10-1/F2/F2-raw.json`); also 50 D arm (8) on Tier B |
| 22 | 8 | `b7eec7507afaee89be2cd16e68934daaf0b6cdf8bf2012cdf84e66ea5071f77f` | 499016 | 960x540 | task 50 D arm (8) control ten | **SPENT** | **SPENT** 50 D arm (8), unaborted | 53 F.2 step (2), 2026-09-20 11:17-11:18Z, pixel front end once and `video_embeds` once (`bench/53/gx10-1/F2/F2-raw.json`); also 50 D arm (8) on Tier B |
| 30 | 8 | `8678da5ff9d9a423b1558d064438f24db90dc40d1340835e2253d19e70f89be1` | 452754 | 960x540 | task 50 D arm (8) control ten | **SPENT** | **SPENT** 50 D arm (8), unaborted | 53 F.2 step (2), 2026-09-20 11:17-11:18Z, pixel front end once and `video_embeds` once (`bench/53/gx10-1/F2/F2-raw.json`); also 50 D arm (8) on Tier B |
| 38 | 8 | `e7ac5b82fe61b6bc8e8e2959a6ca31d2b43b1d18a1883c459836b40b47562497` | 227189 | 960x540 | task 50 D arm (8) control ten | **SPENT** | **SPENT** 50 D arm (8), unaborted | 53 F.2 step (2), 2026-09-20 11:17-11:18Z, pixel front end once and `video_embeds` once (`bench/53/gx10-1/F2/F2-raw.json`); also 50 D arm (8) on Tier B |
| 46 | 8 | `ece324216eb1adc7eef525c654a6aeddb0c2ece30632ecc72a51bf18033a8765` | 212087 | 960x540 | task 50 D arm (8) control ten | **SPENT** | **SPENT** 50 D arm (8), unaborted | 53 F.2 step (2), 2026-09-20 11:17-11:18Z, pixel front end once and `video_embeds` once (`bench/53/gx10-1/F2/F2-raw.json`); also 50 D arm (8) on Tier B |

These ten are the clips `partD/mkcold.py` calls *"every clip this task has sent
to Tier B"*. Six separate arms build them with the same `clip_at(8.0*i)`:
`p1_clips.py`, `p2_probe.py`, `p3_tts.py`, `p5_tts_separated.py`, `p5b_arm.py`
(load arm) and `p6_abort.py`.

**`p1_clips.py` sent each of its ten to Tier B and then to Tier A** -- the same
clip, both engines (`p1_clips.json`: ten rows, `err: null`, a TTFT recorded on
each side). That is why the Tier A spend list is longer than the twelve named in
section 2, and it is the one thing in the record that the allocation I was given
did not mention. It costs nothing here: none of the eighteen sits at 0 mod 8.

## What "UNSPENT" is standing on

Not a probe. Three things, all of them arguments from the record:

1. **The builder is deterministic.** 34 clips were rebuilt from the archive and
   compared against every digest committed anywhere in `bench/`: all six f8 and
   all six f5 of `render-xfer-MANIFEST.sha256`, all ten of
   `partD/cold_clips.json`, all six of `C4/clips.json`, all six of
   `C4-dual.json`. **Every one reproduces exactly.** So (offset, frame count,
   max_edge) names a clip, and rebuilding an offset that was sent gives back the
   bytes that were sent.
2. **Byte novelty.** The eighteen were hashed against 56 recorded-or-rebuilt
   digests and against 123 Tier A pixel-path windows reconstructed from
   `partB/qualityB.json`, `partC/framesC.json`,
   `partC/framesC_CONTAMINATED.json`, `partC/abortC.json` and
   `partC/abortC5.json` -- every window those runs actually sent, rebuilt at its
   own recorded first-frame timestamp and frame count. **Zero collisions**, and
   the eighteen are mutually distinct. Each of those 123 reconstructions also
   reproduces the mp4 byte count recorded when it was sent, which is what makes
   the reconstruction trustworthy.
3. **The residue structure.** Everything the record ever sent at 8 frames sits at
   offsets 0, 2 or 6 mod 8. The twelve built for gx10-2 are every offset at 4 mod
   8 from 4 to 92 -- the one class no arm has touched on either engine.

What this does **not** establish: that no request outside this repository ever
carried these bytes, and that no other cache key (prefix cache, the render
route's own state) is warm for a related request. Task 50 Part H posted
render-server payloads for the f8 and f5 scenes to Tier A, and R3 rendered the
offset-2.0 clip once on Tier A's live `/render` route. Those carry embeddings or
token ids, not the mp4, so they do not enter the multimodal cache under the clip's
key -- but they are on the record and a future reader should know they happened.

## Provenance

* Archive: `~/bench-archive/31/34-c3-enter-dwell-leave` -- 999 manifest rows, 682
  `fresh`, 124.876 s span, recorded 2026-09-13T07:10:53Z. Read-only here; nothing
  was written into it. It never leaves gx10-1 (it contains a face -- task 31 C.3).
* Builder: `perception/src/perception/sev.py::build_clip`, `fps=2.0`,
  `max_edge=960`, run under `/home/ryan/venvs/perception-faces/bin/python`
  (cv2 5.0.0, numpy 2.5.3), which reproduces `scene-1-f8` bit-for-bit.
* Nothing in this task sent a request to any engine. No container was touched.


## Task 56 arm D -- 28 clips spent on Tier A (arm D: recipe image + nvidia NVFP4), 2026-09-21

Transcribed from `bench/56/gx10-1/arm-D-20260921T071829Z/clip-spend.jsonl`, where each was
marked SPENT before it was sent. Built by `bench/56/gx10-1/build_flood_clips.py` into
`/var/tmp/t56-clips/` (production `build_clip`, fps 2.0, max_edge 960). Spent on this engine
boot only (proc start 1789971945.26); a clip is SPENT for Tier A regardless of later boots.

| clip | sha256 (16) | sent (UTC) | Tier A | Tier B |
|---|---|---|---|---|
| t56-off0000p5-f8.mp4 | 2cd2bf95cfe5bc34 | 2026-09-21T07:23:19.125Z | SPENT (arm D) | unspent |
| t56-off0001p5-f8.mp4 | ed505d9e5ecc7222 | 2026-09-21T07:23:26.127Z | SPENT (arm D) | unspent |
| t56-off0002p5-f8.mp4 | c405896dc0136483 | 2026-09-21T07:23:33.126Z | SPENT (arm D) | unspent |
| t56-off0003p5-f8.mp4 | 8435d3dcae41093f | 2026-09-21T07:23:40.127Z | SPENT (arm D) | unspent |
| t56-off0004p5-f8.mp4 | aa8153c1f2ca347d | 2026-09-21T07:23:47.128Z | SPENT (arm D) | unspent |
| t56-off0005p5-f8.mp4 | 7fd31a0ce3fc2941 | 2026-09-21T07:23:54.126Z | SPENT (arm D) | unspent |
| t56-off0006p5-f8.mp4 | f6a57bf4c32f77b2 | 2026-09-21T07:24:01.127Z | SPENT (arm D) | unspent |
| t56-off0007p5-f8.mp4 | 8622a14240f11882 | 2026-09-21T07:24:08.126Z | SPENT (arm D) | unspent |
| t56-off0008p5-f8.mp4 | 2a69a14d92391878 | 2026-09-21T07:24:15.127Z | SPENT (arm D) | unspent |
| t56-off0009p5-f8.mp4 | f57cbdc808e0fef3 | 2026-09-21T07:24:22.127Z | SPENT (arm D) | unspent |
| t56-off0010p5-f8.mp4 | cdb378f47e7e282e | 2026-09-21T07:24:29.127Z | SPENT (arm D) | unspent |
| t56-off0011p5-f8.mp4 | 7b745e948d2e9c92 | 2026-09-21T07:24:36.127Z | SPENT (arm D) | unspent |
| t56-off0012p5-f8.mp4 | 2bd61be3254a2ea5 | 2026-09-21T07:24:43.127Z | SPENT (arm D) | unspent |
| t56-off0013p5-f8.mp4 | cb8b845eb18dbe9c | 2026-09-21T07:24:50.127Z | SPENT (arm D) | unspent |
| t56-off0014p5-f8.mp4 | 4719eb4d60736cee | 2026-09-21T07:24:57.128Z | SPENT (arm D) | unspent |
| t56-off0015p5-f8.mp4 | 5c509b4949107632 | 2026-09-21T07:25:04.127Z | SPENT (arm D) | unspent |
| t56-off0016p5-f8.mp4 | 974dc530da0533ef | 2026-09-21T07:25:11.127Z | SPENT (arm D) | unspent |
| t56-off0017p5-f8.mp4 | 9a07c2de16af9f6f | 2026-09-21T07:25:18.127Z | SPENT (arm D) | unspent |
| t56-off0018p5-f8.mp4 | f8e4174bc2da81f9 | 2026-09-21T07:25:25.127Z | SPENT (arm D) | unspent |
| t56-off0019p5-f8.mp4 | bd669348a4631ee4 | 2026-09-21T07:25:32.127Z | SPENT (arm D) | unspent |
| t56-off0020p5-f8.mp4 | f686b944af1f1065 | 2026-09-21T07:25:39.127Z | SPENT (arm D) | unspent |
| t56-off0021p5-f8.mp4 | 2bb9d5a8377069a2 | 2026-09-21T07:25:46.127Z | SPENT (arm D) | unspent |
| t56-off0022p5-f8.mp4 | da294449800f664b | 2026-09-21T07:25:53.126Z | SPENT (arm D) | unspent |
| t56-off0023p5-f8.mp4 | 301af62328bb53b3 | 2026-09-21T07:26:00.127Z | SPENT (arm D) | unspent |
| t56-off0024p5-f8.mp4 | 79e77b8208512cc4 | 2026-09-21T07:26:07.127Z | SPENT (arm D) | unspent |
| t56-off0025p5-f8.mp4 | 40734e2ce51c0ee3 | 2026-09-21T07:26:14.127Z | SPENT (arm D) | unspent |
| t56-off0026p5-f8.mp4 | 51949eeeacd507f8 | 2026-09-21T07:26:21.127Z | SPENT (arm D) | unspent |
| t56-off0027p5-f8.mp4 | aa3d2ebf1a4a0e92 | 2026-09-21T07:26:28.127Z | SPENT (arm D) | unspent |

## Task 56 arm B -- 26 clips spent on Tier A (vendor image + nvidia NVFP4), 2026-09-21

Transcribed from `bench/56/gx10-1/arm-B-20260921T074215Z/clip-spend.jsonl`; each marked SPENT before it was sent.

| clip | sha256 (16) | sent (UTC) | Tier A | Tier B |
|---|---|---|---|---|
| t56-off0028p5-f8.mp4 | 2d848bb5deee78a8 | 2026-09-21T07:46:57.854Z | SPENT (arm B) | unspent |
| t56-off0029p5-f8.mp4 | c7d1c6460997de36 | 2026-09-21T07:47:04.856Z | SPENT (arm B) | unspent |
| t56-off0030p5-f8.mp4 | 710eadcca65fec70 | 2026-09-21T07:47:11.855Z | SPENT (arm B) | unspent |
| t56-off0031p5-f8.mp4 | 16085257d3d5a45a | 2026-09-21T07:47:18.854Z | SPENT (arm B) | unspent |
| t56-off0032p5-f8.mp4 | 9dd8c8300acbdcb0 | 2026-09-21T07:47:25.855Z | SPENT (arm B) | unspent |
| t56-off0033p5-f8.mp4 | b1ccad7a90f29eab | 2026-09-21T07:47:32.855Z | SPENT (arm B) | unspent |
| t56-off0034p5-f8.mp4 | 5eaa316f9c9618ce | 2026-09-21T07:47:39.856Z | SPENT (arm B) | unspent |
| t56-off0035p5-f8.mp4 | 7ae3520576ac1cb9 | 2026-09-21T07:47:46.855Z | SPENT (arm B) | unspent |
| t56-off0036p5-f8.mp4 | 8c5007d7fb32ab50 | 2026-09-21T07:47:53.855Z | SPENT (arm B) | unspent |
| t56-off0037p5-f8.mp4 | 5295bffcac0884e9 | 2026-09-21T07:48:00.854Z | SPENT (arm B) | unspent |
| t56-off0039p5-f8.mp4 | 903db72359674213 | 2026-09-21T07:48:07.856Z | SPENT (arm B) | unspent |
| t56-off0040p5-f8.mp4 | 66f4d2feace1f253 | 2026-09-21T07:48:14.856Z | SPENT (arm B) | unspent |
| t56-off0041p5-f8.mp4 | 98a72717147472c2 | 2026-09-21T07:48:21.855Z | SPENT (arm B) | unspent |
| t56-off0042p5-f8.mp4 | 53def088b9bfc42a | 2026-09-21T07:48:28.854Z | SPENT (arm B) | unspent |
| t56-off0043p5-f8.mp4 | b8089b443b46c62c | 2026-09-21T07:48:35.855Z | SPENT (arm B) | unspent |
| t56-off0044p5-f8.mp4 | 5770d5fd5b684caf | 2026-09-21T07:48:42.855Z | SPENT (arm B) | unspent |
| t56-off0045p5-f8.mp4 | fa4f39c5e0598655 | 2026-09-21T07:48:49.854Z | SPENT (arm B) | unspent |
| t56-off0046p5-f8.mp4 | 8b10340105f68a5b | 2026-09-21T07:48:56.854Z | SPENT (arm B) | unspent |
| t56-off0047p5-f8.mp4 | aa51f19ca9f20d7b | 2026-09-21T07:49:03.855Z | SPENT (arm B) | unspent |
| t56-off0048p5-f8.mp4 | 78113a4c994f9f87 | 2026-09-21T07:49:10.856Z | SPENT (arm B) | unspent |
| t56-off0049p5-f8.mp4 | 0caf428df8f7d2c8 | 2026-09-21T07:49:17.856Z | SPENT (arm B) | unspent |
| t56-off0050p5-f8.mp4 | 8a4d462bbaf8845f | 2026-09-21T07:49:24.854Z | SPENT (arm B) | unspent |
| t56-off0051p5-f8.mp4 | 63adccd391fe1e36 | 2026-09-21T07:49:31.855Z | SPENT (arm B) | unspent |
| t56-off0052p5-f8.mp4 | 03fe0aca266a59ba | 2026-09-21T07:49:38.855Z | SPENT (arm B) | unspent |
| t56-off0053p5-f8.mp4 | 688ec6289c2357c1 | 2026-09-21T07:49:45.854Z | SPENT (arm B) | unspent |
| t56-off0054p5-f8.mp4 | 255fffe20eb654af | 2026-09-21T07:49:52.855Z | SPENT (arm B) | unspent |

## Task 56 arm A -- 22 clips spent on Tier A (the old engine: vendor image + RadixArk fp8hybrid), 2026-09-21

Transcribed from `bench/56/gx10-1/arm-A-20260921T080545Z/clip-spend.jsonl`; each marked SPENT before it was sent.

| clip | sha256 (16) | sent (UTC) | Tier A | Tier B |
|---|---|---|---|---|
| t56-off0055p5-f8.mp4 | c6d56835e302af55 | 2026-09-21T08:09:49.273Z | SPENT (arm A) | unspent |
| t56-off0056p5-f8.mp4 | 395bab4c1699c34c | 2026-09-21T08:09:56.274Z | SPENT (arm A) | unspent |
| t56-off0057p5-f8.mp4 | 4eda0f690116a0d5 | 2026-09-21T08:10:03.275Z | SPENT (arm A) | unspent |
| t56-off0058p5-f8.mp4 | 9d35e99438670eea | 2026-09-21T08:10:10.272Z | SPENT (arm A) | unspent |
| t56-off0059p5-f8.mp4 | f288d533b3e37187 | 2026-09-21T08:10:17.273Z | SPENT (arm A) | unspent |
| t56-off0060p5-f8.mp4 | 4f55bbb39659b58f | 2026-09-21T08:10:24.274Z | SPENT (arm A) | unspent |
| t56-off0061p5-f8.mp4 | c7b86e2b080d3d36 | 2026-09-21T08:10:31.272Z | SPENT (arm A) | unspent |
| t56-off0062p5-f8.mp4 | 57b97ae6fb273fd1 | 2026-09-21T08:10:38.274Z | SPENT (arm A) | unspent |
| t56-off0063p5-f8.mp4 | 37c66e17013b505f | 2026-09-21T08:10:45.274Z | SPENT (arm A) | unspent |
| t56-off0064p5-f8.mp4 | 92a3c49f42b35fe7 | 2026-09-21T08:10:52.272Z | SPENT (arm A) | unspent |
| t56-off0065p5-f8.mp4 | af17fb918f3e2323 | 2026-09-21T08:10:59.274Z | SPENT (arm A) | unspent |
| t56-off0066p5-f8.mp4 | ea4619d3ca987ebf | 2026-09-21T08:11:06.275Z | SPENT (arm A) | unspent |
| t56-off0067p5-f8.mp4 | 1ae93b2ef1541514 | 2026-09-21T08:11:13.273Z | SPENT (arm A) | unspent |
| t56-off0068p5-f8.mp4 | cdb9e4a266b9f908 | 2026-09-21T08:11:20.275Z | SPENT (arm A) | unspent |
| t56-off0069p5-f8.mp4 | 48fd4df85e5bf35b | 2026-09-21T08:11:27.272Z | SPENT (arm A) | unspent |
| t56-off0070p5-f8.mp4 | e5f4484e03b1c282 | 2026-09-21T08:11:34.273Z | SPENT (arm A) | unspent |
| t56-off0071p5-f8.mp4 | 616a2b4d2c8268d6 | 2026-09-21T08:11:41.274Z | SPENT (arm A) | unspent |
| t56-off0072p5-f8.mp4 | d4a44fd9a542b752 | 2026-09-21T08:11:48.272Z | SPENT (arm A) | unspent |
| t56-off0073p5-f8.mp4 | 1b678891240cde2e | 2026-09-21T08:11:55.274Z | SPENT (arm A) | unspent |
| t56-off0074p5-f8.mp4 | ffc93ab67a8de3ef | 2026-09-21T08:12:02.274Z | SPENT (arm A) | unspent |
| t56-off0075p5-f8.mp4 | 70a68c82e37fbfe8 | 2026-09-21T08:12:09.272Z | SPENT (arm A) | unspent |
| t56-off0076p5-f8.mp4 | dfbb4ad01d5f9581 | 2026-09-21T08:12:16.274Z | SPENT (arm A) | unspent |

## Task 56 arm C -- 27 clips spent on Tier A (recipe image + EXL3 K4.25), 2026-09-21

Transcribed from `bench/56/gx10-1/arm-C-20260921T084608Z/clip-spend.jsonl`; each marked SPENT before it was sent.

| clip | sha256 (16) | sent (UTC) | Tier A | Tier B |
|---|---|---|---|---|
| t56-off0077p5-f8.mp4 | 70127436667a876a | 2026-09-21T08:52:11.962Z | SPENT (arm C) | unspent |
| t56-off0078p5-f8.mp4 | 767e634544463c70 | 2026-09-21T08:52:18.964Z | SPENT (arm C) | unspent |
| t56-off0079p5-f8.mp4 | 5db8f7b0bfa2aa34 | 2026-09-21T08:52:25.963Z | SPENT (arm C) | unspent |
| t56-off0080p5-f8.mp4 | b8392643fcb774b2 | 2026-09-21T08:52:32.963Z | SPENT (arm C) | unspent |
| t56-off0081p5-f8.mp4 | de96768d5ee94868 | 2026-09-21T08:52:39.962Z | SPENT (arm C) | unspent |
| t56-off0082p5-f8.mp4 | 46301dfb22f1c36b | 2026-09-21T08:52:46.962Z | SPENT (arm C) | unspent |
| t56-off0083p5-f8.mp4 | 8e02a91041d4dc0a | 2026-09-21T08:52:53.963Z | SPENT (arm C) | unspent |
| t56-off0084p5-f8.mp4 | 2ac1508b039e3207 | 2026-09-21T08:53:00.963Z | SPENT (arm C) | unspent |
| t56-off0085p5-f8.mp4 | 21a4635251fedbbe | 2026-09-21T08:53:07.962Z | SPENT (arm C) | unspent |
| t56-off0087p5-f8.mp4 | 6ad344b4b6d762ef | 2026-09-21T08:53:14.962Z | SPENT (arm C) | unspent |
| t56-off0088p5-f8.mp4 | 5136f4f4bc5b543c | 2026-09-21T08:53:21.963Z | SPENT (arm C) | unspent |
| t56-off0089p5-f8.mp4 | ada51e32c25e812e | 2026-09-21T08:53:28.964Z | SPENT (arm C) | unspent |
| t56-off0090p5-f8.mp4 | f50d86ecf255e93a | 2026-09-21T08:53:35.963Z | SPENT (arm C) | unspent |
| t56-off0091p5-f8.mp4 | 19822c2796845c42 | 2026-09-21T08:53:42.962Z | SPENT (arm C) | unspent |
| t56-off0092p5-f8.mp4 | 1e82cff11f933c12 | 2026-09-21T08:53:49.961Z | SPENT (arm C) | unspent |
| t56-off0093p5-f8.mp4 | 49fc3ebb9500b27e | 2026-09-21T08:53:56.963Z | SPENT (arm C) | unspent |
| t56-off0094p5-f8.mp4 | 04daa5725394c8d5 | 2026-09-21T08:54:03.963Z | SPENT (arm C) | unspent |
| t56-off0095p5-f8.mp4 | b9e6f88e00aff075 | 2026-09-21T08:54:10.962Z | SPENT (arm C) | unspent |
| t56-off0096p5-f8.mp4 | eb6c1c313a8f3e7b | 2026-09-21T08:54:17.963Z | SPENT (arm C) | unspent |
| t56-off0097p5-f8.mp4 | 0aceaa560159fcc9 | 2026-09-21T08:54:24.963Z | SPENT (arm C) | unspent |
| t56-off0098p5-f8.mp4 | 4ff36c3e759b48f7 | 2026-09-21T08:54:31.962Z | SPENT (arm C) | unspent |
| t56-off0099p5-f8.mp4 | 0de46521827b4bb2 | 2026-09-21T08:54:38.962Z | SPENT (arm C) | unspent |
| t56-off0100p5-f8.mp4 | 43c4dcc2ac6ecc06 | 2026-09-21T08:54:45.963Z | SPENT (arm C) | unspent |
| t56-off0101p5-f8.mp4 | c9034ddf8da16c78 | 2026-09-21T08:54:52.962Z | SPENT (arm C) | unspent |
| t56-off0102p5-f8.mp4 | 5bfea15339a80f02 | 2026-09-21T08:54:59.963Z | SPENT (arm C) | unspent |
| t56-off0103p5-f8.mp4 | 88d7a5c6b2c85bf9 | 2026-09-21T08:55:06.963Z | SPENT (arm C) | unspent |
| t56-off0104p5-f8.mp4 | 5f02343dd135e230 | 2026-09-21T08:55:13.961Z | SPENT (arm C) | unspent |
