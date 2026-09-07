# task 15 D.3: Ryan's spoken turns on the head link
# generated 2026-09-07T03:11:42+00:00
# window 2026-09-07T02:54:45Z .. 2026-09-07T03:05:00Z, session reachy, store /home/ryan/.local/share/hexapod/hexapod.db (mode=ro)
# Pi journal: bench/15/partD/21-d3-pi-journal-masked.txt (masked at capture)
# Part E pull windows read from bench/15/partE/runs/*.summary.json:
#   link-10fps   03:01:36 .. 03:02:36Z  10.0 fps  http://192.168.88.2:8765/camera/latest.jpg
#   link-15fps   03:02:42 .. 03:03:42Z  15.0 fps  http://192.168.88.2:8765/camera/latest.jpg
#   link-5fps    03:00:31 .. 03:01:30Z  5.0 fps  http://192.168.88.2:8765/camera/latest.jpg
#   wifi-10fps   03:03:56 .. 03:04:56Z  10.0 fps  http://10.0.0.43:8765/camera/latest.jpg

| # | turn (UTC) | run | state | anchor | STT text | eos>final s | TTFT s | eos>1st clause s | **eos>1st audio s** | 1st clause>audio s | total s | underruns | behind % | chunks | prompt / cached | Part E pull |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 02:59:13.358 | `r882ae001b3f4` | FINAL | speech_end | "Hi Richie." | 0.405 | 0.212 | 1.784 | **2.970** | 1.186 | 3.92 | 1 | 30.6 | 66 | 17,445 / 17,248 | none |
| 2 | 02:59:21.361 | `r171fc7dc07cf` | FINAL | speech_end | "What are you up?" | 0.396 | 0.220 | 1.319 | **2.199** | 0.880 | 10.56 | 1 | 34.5 | 234 | 19,024 / 18,816 | none |
| 3 | 02:59:32.374 | `r15686f9ff727` | FINAL | speech_end | "Okay, that's good." | 0.399 | 1.659 | 6.245 | **8.274** | 2.029 | 11.72 | 0 | 0.0 | 136 | 20,694 / 20,384 | none |
| 4 | 02:59:46.339 | `r3186d171c539` | ABORTED | speech_end | "No, I'm I've had a few tomatoes" | 0.398 | 0.609 | - | **-** | - | - | - | - | - | - | none |
| 5 | 02:59:48.239 | `r40a74eb0d22a` | FINAL | speech_end | "If you leave some. I'll eat" | 0.477 | 3.656 | 5.635 | **6.513** | 0.877 | 13.58 | 0 | 41.8 | 254 | 22,421 / 21,952 | none |
| 6 | 03:00:03.974 | `rc1824462a1a8` | FINAL | speech_end | "Yes, re you're gonna get tomatoes." | 0.395 | 0.430 | 1.994 | **2.863** | 0.869 | 14.65 | 1 | 24.1 | 446 | 25,503 / 25,088 | none |
| 7 | 03:00:27.559 | `r842b4fdb80f5` | FINAL | speech_end | "Did you say that you're a vegetable adjacent robot?" | 0.408 | 0.777 | 6.277 | **7.639** | 1.362 | 23.50 | 2 | 67.0 | 690 | 27,074 / 26,656 | link-5fps |
| 8 | 03:02:25.284 | `r427a7b6a1046` | FINAL | commit | "Hi." | 0.047 | 0.211 | 0.478 | **1.356** | 0.878 | 7.42 | 2 | 73.4 | 198 | 17,448 / 17,248 | link-10fps |
| 9 | 03:02:43.349 | `ra0aabbe1298d` | FINAL | commit | "You're kind of echoing again." | 0.054 | 0.292 | 1.046 | **1.916** | 0.870 | 4.96 | 1 | 29.2 | 154 | 19,105 / 18,816 | link-15fps |
| 10 | 03:02:50.377 | `r886e81ec1b5a` | FINAL | speech_end | "Yeah, if it's just me maybe cause my door's open." | 0.460 | 2.030 | 4.309 | **5.179** | 0.870 | 16.38 | 1 | 25.3 | 492 | 20,780 / 20,384 | link-15fps |
| 11 | 03:03:14.006 | `r530dc4fe248f` | FINAL | speech_end | "No wait'." | 0.406 | 0.236 | 0.868 | **1.939** | 1.071 | 2.89 | 4 | 0.0 | 32 | 22,149 / 21,952 | link-15fps |
| 12 | 03:03:17.403 | `r9a2c679abb37` | ABORTED | speech_end | "Saying the same things that. or." | 2.400 | - | - | **-** | - | - | - | - | - | - | link-15fps |
| 13 | 03:03:24.451 | `rf380cf109331` | FINAL | speech_end | "It's not too bad." | 0.415 | 3.324 | 3.974 | **6.248** | 2.274 | 7.06 | 1 | 19.4 | 66 | 23,807 / 23,520 | link-15fps |
| 14 | 03:03:42.271 | `rb1eb7966687e` | FINAL | speech_end | "I don't think we get there yet." | 0.393 | 0.320 | 1.501 | **2.383** | 0.883 | 3.32 | 1 | 6.7 | 70 | 26,979 / 26,656 | link-15fps |
| 15 | 03:03:46.008 | `ra1529689ed20` | ABORTED | commit | "That's" | 0.041 | - | - | **-** | - | - | - | - | - | - | none |
| 16 | 03:03:49.446 | `r027a53035c4a` | ABORTED | speech_end | "I wonder if as we un" | 0.396 | - | - | **-** | - | - | - | - | - | - | none |
| 17 | 03:03:51.458 | `rc06b97ca1285` | FINAL | speech_end | "There's like a" | 0.420 | 0.611 | 1.524 | **2.286** | 0.762 | 3.48 | 2 | 0.0 | 110 | 28,526 / 28,224 | none |
| 18 | 03:04:34.366 | `rf211deeb8642` | FINAL | speech_end | "We've done everything we can access on this side." | 0.392 | 0.330 | 1.504 | **2.376** | 0.872 | 8.75 | 3 | 73.9 | 212 | 17,666 / 17,248 | wifi-10fps (Wi-Fi) |
| 19 | 03:04:49.619 | `r72dfffe26417` | ABORTED | speech_end | "We were just down there" | 0.397 | 0.222 | 0.736 | **1.622** | 0.885 | 2.51 | - | - | - | - | wifi-10fps (Wi-Fi) |
| 20 | 03:04:52.057 | `ra067df6ecf96` | ABORTED | speech_end | "At the inch of the yellow" | 0.409 | 2.228 | 3.137 | **4.008** | 0.871 | 4.95 | - | - | - | - | wifi-10fps (Wi-Fi) |
| 21 | 03:04:56.581 | `r6d6ae9f57de3` | FINAL | commit | "Building right." | 0.090 | 2.943 | 5.170 | **6.048** | 0.878 | 17.09 | 3 | 71.3 | 448 | 20,687 / 20,384 | none |

mic-row pairing: max |turn ts - mic turn_marks ts| = 62 ms over 21 turns; 0 turn(s) outside 200 ms

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 21 | 0.398 | 0.460 | 0.041 | 2.400 |
| send -> first delta (TTFT) s | 18 | 0.609 | 3.324 | 0.211 | 3.656 |
| eos -> first clause s | 17 | 1.784 | 6.245 | 0.478 | 6.277 |
| **eos -> first audio s** | 17 | 2.863 | 7.639 | 1.356 | 8.274 |
| first clause -> first audio s | 17 | 0.878 | 2.029 | 0.762 | 2.274 |
| total (eos -> audio.end) s | 17 | 7.420 | 17.095 | 2.511 | 23.504 |
| prompt tokens | 15 | 20,780 | 27,074 | 17,445 | 28,526 |
| cached tokens | 15 | 20,384 | 26,656 | 17,248 | 28,224 |
| underruns per turn | 15 | 1 | 3 | 0 | 4 |
| behind, % of the reply's own wall | 15 | 29.2 | 73.4 | 0.0 | 73.9 |

- turns: **21**; reached FINAL: **15**; ABORTED: 6
- underruns / chunks over the joined turns: **23 / 3608** = **0.64 per 100 chunks**
- turns whose audio overlapped a Part E pull window: **11 of 21**
- gate `presence:no-perception rest:awake floor:solo`: 20
- gate `presence:no-perception rest:awake floor:name`: 1

### `speech_end`-anchored turns only -- the population task 13 check 1 and task 14 Part F report  (n=17 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 17 | 0.405 | 0.477 | 0.392 | 2.400 |
| send -> first delta (TTFT) s | 15 | 0.609 | 3.324 | 0.212 | 3.656 |
| eos -> first clause s | 14 | 1.994 | 6.245 | 0.736 | 6.277 |
| **eos -> first audio s** | 14 | 2.970 | 7.639 | 1.622 | 8.274 |
| first clause -> first audio s | 14 | 0.883 | 2.029 | 0.762 | 2.274 |
| total (eos -> audio.end) s | 14 | 8.750 | 16.382 | 2.511 | 23.504 |

### before the unplug (eos < 03:00:59Z)  (n=7 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 7 | 0.399 | 0.477 | 0.395 | 0.477 |
| send -> first delta (TTFT) s | 7 | 0.609 | 3.656 | 0.212 | 3.656 |
| eos -> first clause s | 6 | 5.635 | 6.277 | 1.319 | 6.277 |
| **eos -> first audio s** | 6 | 6.513 | 8.274 | 2.199 | 8.274 |
| first clause -> first audio s | 6 | 1.186 | 2.029 | 0.869 | 2.029 |
| total (eos -> audio.end) s | 6 | 13.583 | 23.504 | 3.915 | 23.504 |

### after the replug (eos > 03:01:03Z)  (n=14 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 14 | 0.397 | 0.460 | 0.041 | 2.400 |
| send -> first delta (TTFT) s | 11 | 0.330 | 2.943 | 0.211 | 3.324 |
| eos -> first clause s | 11 | 1.504 | 4.309 | 0.478 | 5.170 |
| **eos -> first audio s** | 11 | 2.376 | 6.048 | 1.356 | 6.248 |
| first clause -> first audio s | 11 | 0.878 | 1.071 | 0.762 | 2.274 |
| total (eos -> audio.end) s | 11 | 4.957 | 16.382 | 2.511 | 17.095 |

### audio overlapping a pull ON THE LINK  (n=8 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 8 | 0.406 | 2.400 | 0.047 | 2.400 |
| send -> first delta (TTFT) s | 7 | 0.320 | 3.324 | 0.211 | 3.324 |
| eos -> first clause s | 7 | 1.501 | 6.277 | 0.478 | 6.277 |
| **eos -> first audio s** | 7 | 2.383 | 7.639 | 1.356 | 7.639 |
| first clause -> first audio s | 7 | 0.883 | 2.274 | 0.870 | 2.274 |
| total (eos -> audio.end) s | 7 | 7.059 | 23.504 | 2.891 | 23.504 |

### no pull on the link at the time  (n=13 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 13 | 0.397 | 0.420 | 0.041 | 0.477 |
| send -> first delta (TTFT) s | 11 | 0.609 | 2.943 | 0.212 | 3.656 |
| eos -> first clause s | 10 | 1.994 | 6.245 | 0.736 | 6.245 |
| **eos -> first audio s** | 10 | 2.970 | 8.274 | 1.622 | 8.274 |
| first clause -> first audio s | 10 | 0.878 | 2.029 | 0.762 | 2.029 |
| total (eos -> audio.end) s | 10 | 10.562 | 17.095 | 2.511 | 17.095 |

- no turn has an eos inside the carrier gap 03:00:59.966 .. 03:01:03.258: True
