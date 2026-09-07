# task 19 window on gx10-2
window : 2026-09-07 13:20:00 .. 2026-09-07 13:40:00 (logging bounds; the brief's measured window sits inside)
host   : gx10-2   bind: 10.0.0.46 (Wi-Fi wlP9s9; enP7s7 has no carrier)
samples: 1135 at 1 Hz

## requests seen, by peer
  tier-b-vllm: 686 lines, 670 from gx10-1 (10.0.0.44)
  tts-qwen3-vc: 97 lines, 97 from gx10-1 (10.0.0.44)
  stt-nemo-speech: 0
0 lines, 0
0 from gx10-1 (10.0.0.44)

## GPU over the window
  util.gpu  mean 25.3%  peak 96%
  power     mean 15.1 W  peak 28.1 W
  temp peak 54 C

## MemFree over the window (GB10: CUDA follows MemFree, not MemAvailable)
  min 41.00 GiB  mean 41.21 GiB  max 41.39 GiB
