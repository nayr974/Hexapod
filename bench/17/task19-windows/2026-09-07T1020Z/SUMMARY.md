# task 19 window 1 on gx10-2
window : 2026-09-07 10:15:00Z .. 11:55:00Z (logging bounds; the brief's
         measured window, 10:20Z-11:50Z, sits inside)
host   : gx10-2   bind: 10.0.0.46 (Wi-Fi wlP9s9; enP7s7 has no carrier)
samples: 5704 at 1 Hz

## requests seen, by peer
  tier-b-vllm:      130 lines,  105 naming gx10-1 (10.0.0.44)
  tts-qwen3-vc:      88 lines,   87 naming gx10-1 (10.0.0.44)
  stt-nemo-speech:    1 lines,    0 naming gx10-1 (10.0.0.44)

  READ THAT SECOND COLUMN CAREFULLY. It counts log lines that CONTAIN the
  peer address, and only the two Python servers write one: uvicorn logs
  'IP:port - "GET ..."' per request, and NeMo-Speech.cpp logs no peer
  address at all. STT's single line this window is its per-session ASR
  config line --
    [asr] mode=streaming head=rnnt left=70 center=1 right=1 attention=72 encoder-frames step=160ms
  -- which is emitted when a session opens. So STT WAS exercised; the zero
  is a property of the engine's logging, not of the traffic. A per-peer
  count of STT needs the socket, not the log.

## GPU over the window
  util.gpu  mean 4.6%  peak 96%
  power     mean 11.6 W  peak 28.2 W
  temp peak 54 C

## MemFree over the window (GB10: CUDA follows MemFree, not MemAvailable)
  min 41.01 GiB  mean 41.74 GiB  max 42.99 GiB

## the engines' own view of the exposure
  NeMo-Speech.cpp logged, unprompted, at start:
    warning: HTTP is listening beyond loopback; configure --api-key and TLS
    before exposing it to an untrusted network
  That is the engine agreeing with what task 17 Part C recorded. The LAN is
  Ryan's home network and this is an experiment; the warning is left
  standing rather than silenced.
