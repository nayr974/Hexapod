# bench/15/partE — task 15 Part E, the camera over the head link

Results: `docs/results/15-head-link-direct.md`, `## Part E`. Worked
2026-09-07 02:55Z–03:22Z on `gx10-1`, repo HEAD `1bd8bda`, robot `rrrobot
0.2.565` / `RRRobot 487a4db`. Nothing was changed on either machine: only
`GET`s of the camera routes over the link and read-only `ssh`.

## Scoping (E.1)

| file | what it is |
|---|---|
| `01-pi-processes.txt` | `ps` on the CM4 — the daemon runs `--no-media`; `rrrobot.main` owns the camera |
| `02-pi-video-devices.txt` | `/dev/video*`, `/dev/media*` |
| `03-pi-v4l2-devices.txt` | `v4l2-ctl --list-devices` — unicam, bcm2835-isp, bcm2835-codec |
| `04-pi-encoders.txt` | `/dev/video11` (H.264 encode) and `/dev/video31` (still JPEG) formats; gst plugin sweep |
| `05-pi-gst-elements.txt` | `gst-inspect-1.0` presence check for the elements a tee branch needs |
| `06-pi-daemon-override.txt` | the daemon override's docstring and its `ENABLE_JPEG_BRANCH = False` wedge note |
| `07-link-reachability.txt` | `:8765` and `:8000` answering over `192.168.88.2` |
| `08-jpeg-headers.txt` | the JPEG response headers (the ETag capture sequence) and the EXIF check — **no capture timestamp** |
| `09-pi-journal-pipeline.txt` | unit lookup for the app's logs |
| `10-daemon-routes.txt` | the daemon's 98 OpenAPI routes — no video route |
| `11-pi-h264-encoder-limits.txt` | `v4l2-ctl` on `/dev/video11`: 1920x1920 max, 25 kbps–25 Mbps, no B-frames |
| `12-gx10-nvdec.txt` | what this box has for NVDEC (libnvcuvid yes; ffmpeg, nvidia gst plugins no) |
| `13-gx10-pyav.txt` | the PyPI `av` wheel is software-only |
| `14-gx10-nvdec-caps.txt` | `GetDecoderCaps` — H.264 8-bit 4:2:0 supported to 8192x8192 |
| `15-pi-daemon-launcher.txt` | `daemon_launcher.sh` and the systemd drop-in: why `--no-media` |
| `16-brain-log-window.txt` | the brain's own log across the windows: 766 lines, 0 ERROR/WARNING |

## Measurement (E.2, E.3)

| file | what it is |
|---|---|
| `pull_frames.py` | the puller: scheduled GETs, per-frame RTT/size/ETag, Pillow decode on a pool |
| `run_window.sh` | one window: `top -b` sampler over ssh + the puller, sampler stopped by PID |
| `nvdec_probe.py` | E.3's GX10 half: libx264-encoded synthetic 720p15 clip decoded through NVDEC |
| `runs/*.jsonl` | one row per request |
| `runs/*.summary.json` | the per-window summary the results table is built from |
| `runs/*.top.txt` | raw `top -b -d 5` from the CM4 during each window |
| `runs/cm4-cpu.txt` | the parsed CPU table |
| `runs/health-by-window.txt` | the app's own camera-consumer counters per window |
| `runs/audio-effects.txt` | `mic-health` and `ws-speak` time series — the audio-side answer |
| `runs/anomalies.txt` | every error, every RTT over 200 ms, every schedule slip |
| `runs/pi-journal-window.txt`, `runs/pi-journal-repeat.txt` | the masked journal (masked by `bench/10/pi_summary.mask_secrets` **before** it reached disk; 0 unmasked `token=`) |
| `runs/repeat-health.txt` | the 180 s confirmation run's health |
| `runs/nvdec-probe.json` | the NVDEC decode numbers |
| `runs/window-times.txt` | the epoch bounds of every window |

## Not here, by the no-large-files-under-bench rule

One sample frame per window and the 32 MB synthetic H.264 clip live on `gx10-1`
at `~/bench-archive/15/partE/`; their sizes and sha256s are in the results.
The 2 700 frames actually pulled were decoded and discarded.
