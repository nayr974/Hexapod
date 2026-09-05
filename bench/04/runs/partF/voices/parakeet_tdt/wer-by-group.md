# WER by group — parakeet_tdt, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/parakeet_tdt/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 49 | 10 | 5 | 64 | 3.03 % |
| `rm2` | 50 | 2142 | 50 | 2 | 7 | 59 | 2.75 % |
| `rm3` | 52 | 2287 | 251 | 15 | 114 | 380 | 16.62 % |
| `rm4` | 48 | 2084 | 108 | 5 | 160 | 273 | 13.10 % |
| **all** | 200 | 8623 | 458 | 32 | 286 | 776 | **9.00 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 221 | 7 | 172 | 400 | 18.12 % |
| `musi` | 52 | 2228 | 90 | 5 | 69 | 164 | 7.36 % |
| `none` | 48 | 2122 | 48 | 8 | 17 | 73 | 3.44 % |
| `tele` | 50 | 2065 | 99 | 12 | 28 | 139 | 6.73 % |
| **all** | 200 | 8623 | 458 | 32 | 286 | 776 | **9.00 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 92 | 8 | 14 | 114 | 2.56 % |
| `far` | 99 | 4168 | 366 | 24 | 272 | 662 | 15.88 % |
| **all** | 200 | 8623 | 458 | 32 | 286 | 776 | **9.00 %** |

