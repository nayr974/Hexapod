# task 19 window 2 on gx10-2 — the ABAB harness turns

window : 2026-09-07 11:55:00Z .. 13:55:00Z, logged continuously.
         Extended twice while running. A live logger's end time cannot be
         changed, so each extension is a fresh sampler pair in a
         subdirectory; `merge_segments.sh` folds them into the merged-*
         files, which are the ones to read.
           11:55Z-13:20Z  this directory
           13:20Z-13:40Z  extension-1320Z/
           13:40Z-13:55Z  extension-1340Z/
host   : gx10-2   bind: 10.0.0.46 (Wi-Fi wlP9s9; enP7s7 has no carrier)
samples: 6841 at 1 Hz, no gap between segments

## requests, by the engines' own logs
  tier-b-vllm:      3822 lines,  3780 naming gx10-1
  tts-qwen3-vc:      145 lines,   144 naming gx10-1
  stt-nemo-speech:     0 lines,     0 naming gx10-1

## connections, by socket (what the logs cannot show)
   1 Hz samples of an established TCP connection on each engine port.
   A session lasting N seconds appears in N rows, so these count PRESENCE,
   not requests.
  stt      10.0.0.44        4913 samples
  stt      10.0.0.46           4 samples
  tier-b   10.0.0.44         277 samples

  THIS IS THE POINT OF THE SOCKET SAMPLER. stt-nemo-speech logged ZERO
  lines this window and carried gx10-1 traffic the whole time. uvicorn
  writes a peer address per request; NeMo-Speech.cpp writes none, and in
  window 2 it did not even write its per-session config line. Judged by the
  log alone, STT looks idle. Judged by the socket, it is the busiest of the
  three. Any count of STT has to come from the socket.

  The 10.0.0.46 rows are this box: 4 samples are a deliberate verification
  session (NOTE-verification-traffic.md) and the rest are local health
  polls. Filter on 10.0.0.44 for gx10-1's traffic.

## GPU over the window
  util.gpu  mean 6.9%  peak 96%
  power     mean 11.9 W  peak 28.1 W
  temp peak 54 C

## MemFree (GB10: CUDA follows MemFree, not MemAvailable)
  min 40.63 GiB  mean 41.29 GiB  max 41.87 GiB

## GPU memory by process, last sample
  pid 28976       439 MiB
  pid 54076     19738 MiB
  pid 93945      5959 MiB
  pid 94404      1106 MiB
