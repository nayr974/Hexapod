# WER by group — nemo_canary, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/nemo_canary/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 30 | 6 | 3 | 39 | 1.85 % |
| `rm2` | 50 | 2142 | 44 | 0 | 8 | 52 | 2.43 % |
| `rm3` | 52 | 2287 | 93 | 12 | 372 | 477 | 20.86 % |
| `rm4` | 48 | 2084 | 46 | 2 | 293 | 341 | 16.36 % |
| **all** | 200 | 8623 | 213 | 20 | 676 | 909 | **10.54 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 49 | 2 | 468 | 519 | 23.51 % |
| `musi` | 52 | 2228 | 81 | 4 | 72 | 157 | 7.05 % |
| `none` | 48 | 2122 | 33 | 11 | 18 | 62 | 2.92 % |
| `tele` | 50 | 2065 | 50 | 3 | 118 | 171 | 8.28 % |
| **all** | 200 | 8623 | 213 | 20 | 676 | 909 | **10.54 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 65 | 3 | 21 | 89 | 2.00 % |
| `far` | 99 | 4168 | 148 | 17 | 655 | 820 | 19.67 % |
| **all** | 200 | 8623 | 213 | 20 | 676 | 909 | **10.54 %** |

