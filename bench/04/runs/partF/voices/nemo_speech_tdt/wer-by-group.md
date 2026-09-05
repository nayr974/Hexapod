# WER by group — nemo_speech_tdt, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/nemo_speech_tdt/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 65 | 10 | 8 | 83 | 3.93 % |
| `rm2` | 50 | 2142 | 70 | 5 | 12 | 87 | 4.06 % |
| `rm3` | 52 | 2287 | 272 | 17 | 118 | 407 | 17.80 % |
| `rm4` | 48 | 2084 | 144 | 5 | 156 | 305 | 14.64 % |
| **all** | 200 | 8623 | 551 | 37 | 294 | 882 | **10.23 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 242 | 13 | 191 | 446 | 20.20 % |
| `musi` | 52 | 2228 | 126 | 8 | 50 | 184 | 8.26 % |
| `none` | 48 | 2122 | 56 | 4 | 19 | 79 | 3.72 % |
| `tele` | 50 | 2065 | 127 | 12 | 34 | 173 | 8.38 % |
| **all** | 200 | 8623 | 551 | 37 | 294 | 882 | **10.23 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 120 | 9 | 27 | 156 | 3.50 % |
| `far` | 99 | 4168 | 431 | 28 | 267 | 726 | 17.42 % |
| **all** | 200 | 8623 | 551 | 37 | 294 | 882 | **10.23 %** |

