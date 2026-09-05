# WER by group — nemo_speech_stream, VOiCES, unpaced

per_utt: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices/nemo_speech_stream/per_utt.csv`  
manifest: `/home/ryan/Repos/Hexapod/bench/04/corpus-far/voices/manifest.tsv`  
subset: `all`, 200 utterances, N = 8623 reference words, 0 with no hypothesis  
pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.

## by `room`

| room | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rm1` | 50 | 2110 | 94 | 9 | 15 | 118 | 5.59 % |
| `rm2` | 50 | 2142 | 108 | 8 | 12 | 128 | 5.98 % |
| `rm3` | 52 | 2287 | 273 | 11 | 323 | 607 | 26.54 % |
| `rm4` | 48 | 2084 | 117 | 13 | 256 | 386 | 18.52 % |
| **all** | 200 | 8623 | 592 | 41 | 606 | 1239 | **14.37 %** |

## by `distractor`

| distractor | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `babb` | 50 | 2208 | 180 | 4 | 370 | 554 | 25.09 % |
| `musi` | 52 | 2228 | 169 | 11 | 99 | 279 | 12.52 % |
| `none` | 48 | 2122 | 99 | 8 | 25 | 132 | 6.22 % |
| `tele` | 50 | 2065 | 144 | 18 | 112 | 274 | 13.27 % |
| **all** | 200 | 8623 | 592 | 41 | 606 | 1239 | **14.37 %** |

## by `mic`

| mic | utts | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clo` | 101 | 4455 | 184 | 20 | 38 | 242 | 5.43 % |
| `far` | 99 | 4168 | 408 | 21 | 568 | 997 | 23.92 % |
| **all** | 200 | 8623 | 592 | 41 | 606 | 1239 | **14.37 %** |

