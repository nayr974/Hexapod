TASK 53 C.4 -- gx10-1 -- WHAT TIER A'S PIXEL FRONT END COSTS TODAY
Measured 2026-09-20T10:45Z..10:50Z.  Engine 127.0.0.1:18300, container
qwen38-flash, image qwen38-flash-dgx:video-embeds-2, /version
0.1.dev20073+g8e685d198, model qwen3.8-flash-next.  Container had been up 19
minutes and had served 2 requests when measurement began.

TRANSPORT: every request is `video_url` with a base64 mp4 data URI plus SEV's
own PROMPT -- the shape perception's SEV already sends.  NO `video_embeds` or
any other `*_embeds` content part was constructed, sent, or attempted.

DEFINITION (gx10-2's, unchanged, so the two boxes compare):
    admission = client_total - (request_queue_time_delta + request_inference_time_delta)
  client_total = POST to last byte of the stream (stream=True, SEV's shape).
  Subtrahends are deltas of the engine's OWN Prometheus counters:
      vllm:request_queue_time_seconds_sum      (and _count, to prove n=1)
      vllm:request_inference_time_seconds_sum  (and _count, to prove n=1)
  The _sum counters only move when a request FINISHES, so after each response
  the reader POLLS /metrics until both _count deltas reach 1 before subtracting.
  Reading them immediately returns the PREVIOUS request's totals.

FILES
  clips.json        the six scene-N-f8 clips rebuilt on gx10-1; every sha256
                    reproduces bench/50/gx10-1/render-xfer-MANIFEST.sha256.
  C4-raw.json       arm A = 6 COLD DISTINCT f8 clips (the kept n=6);
                    arm B = scene-1-f8 sent 6 times (the mm-cache trap).
  C4-dual.json      6 further cold clips measured with BOTH instruments at once:
                    this definition AND results 50 Part C's poller.
  C4-controls.json  text-only floor, max_edge 480, max_edge 960.
  No mp4 is stored here.  The clips are reproducible from
  ~/bench-archive/31/34-c3-enter-dwell-leave at offsets 2/10/18/26/34/42 s via
  perception.sev.build_clip(fps=2.0, max_edge=960), 8 frames.

THREE INSTRUMENT FAULTS THIS RUN AVOIDED, RECORDED SO THEY ARE NOT REPEATED
 1. mm-PROCESSOR CACHE.  Sending the mandated clip six times (arm B) gives a
    median of 18.5 ms with a range of 16.6-19.8 ms -- a tight, confident number
    that all but matches gx10-2's Tier B figure and would have read as "V
    survives".  It is an artefact: vllm:mm_cache_hits rises by 1 on every one of
    samples 2..6, and usage shows cached_tokens=1600 as well, so both the pixel
    front end AND most of the prefix prefill were skipped.  Only sample 1 of
    arm B is a measurement.  Arm A uses six DISTINCT clips; mm_cache_hits delta
    is 0 and cached_tokens is 0 on every one.
 2. STALE COUNTERS.  See the polling note above.
 3. THE POLLER IS NOT FREE.  The Part C poller thread costs the process enough
    CPU to inflate client_total, and therefore admission, by roughly 35 ms
    (C4-dual median 128.2 ms vs C4-raw arm A median 91.3 ms on equivalent
    clips).  The headline figures are taken from the poller-free runs.
