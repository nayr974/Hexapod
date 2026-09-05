# WER by group — ct2, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/ct2/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 70 | 10 | 6 | 86 | 4.08 % |
| `rm2` | 50 | 2142 | 71 | 4 | 14 | 89 | 4.15 % |
| `rm3` | 52 | 2287 | 289 | 53 | 218 | 560 | 24.49 % |
| `rm4` | 48 | 2084 | 223 | 31 | 93 | 347 | 16.65 % |
| **all** | 200 | 8623 | 653 | 98 | 331 | 1082 | **12.55 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 272 | 47 | 181 | 500 | 22.64 % |
| `musi` | 52 | 2228 | 159 | 16 | 65 | 240 | 10.77 % |
| `none` | 48 | 2122 | 75 | 12 | 18 | 105 | 4.95 % |
| `tele` | 50 | 2065 | 147 | 23 | 67 | 237 | 11.48 % |
| **all** | 200 | 8623 | 653 | 98 | 331 | 1082 | **12.55 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 157 | 13 | 32 | 202 | 4.53 % |
| `far` | 99 | 4168 | 496 | 85 | 299 | 880 | 21.11 % |
| **all** | 200 | 8623 | 653 | 98 | 331 | 1082 | **12.55 %** |

