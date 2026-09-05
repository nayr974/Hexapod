# WER by group — parakeet_stream, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/parakeet_stream/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 132 | 12 | 27 | 171 | 8.10 % |
| `rm2` | 50 | 2142 | 174 | 13 | 27 | 214 | 9.99 % |
| `rm3` | 52 | 2287 | 375 | 19 | 353 | 747 | 32.66 % |
| `rm4` | 48 | 2084 | 169 | 11 | 315 | 495 | 23.75 % |
| **all** | 200 | 8623 | 850 | 55 | 722 | 1627 | **18.87 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 220 | 9 | 451 | 680 | 30.80 % |
| `musi` | 52 | 2228 | 234 | 14 | 131 | 379 | 17.01 % |
| `none` | 48 | 2122 | 145 | 13 | 34 | 192 | 9.05 % |
| `tele` | 50 | 2065 | 251 | 19 | 106 | 376 | 18.21 % |
| **all** | 200 | 8623 | 850 | 55 | 722 | 1627 | **18.87 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 315 | 18 | 68 | 401 | 9.00 % |
| `far` | 99 | 4168 | 535 | 37 | 654 | 1226 | 29.41 % |
| **all** | 200 | 8623 | 850 | 55 | 722 | 1627 | **18.87 %** |

