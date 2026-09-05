# WER by group — nemo, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/nemo/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 75 | 12 | 13 | 100 | 4.74 % |
| `rm2` | 50 | 2142 | 88 | 3 | 15 | 106 | 4.95 % |
| `rm3` | 52 | 2287 | 255 | 12 | 286 | 553 | 24.18 % |
| `rm4` | 48 | 2084 | 146 | 12 | 202 | 360 | 17.27 % |
| **all** | 200 | 8623 | 564 | 39 | 516 | 1119 | **12.98 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 199 | 3 | 314 | 516 | 23.37 % |
| `musi` | 52 | 2228 | 141 | 8 | 93 | 242 | 10.86 % |
| `none` | 48 | 2122 | 92 | 8 | 14 | 114 | 5.37 % |
| `tele` | 50 | 2065 | 132 | 20 | 95 | 247 | 11.96 % |
| **all** | 200 | 8623 | 564 | 39 | 516 | 1119 | **12.98 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 167 | 22 | 31 | 220 | 4.94 % |
| `far` | 99 | 4168 | 397 | 17 | 485 | 899 | 21.57 % |
| **all** | 200 | 8623 | 564 | 39 | 516 | 1119 | **12.98 %** |

