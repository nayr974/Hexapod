| phase | workload | p50 tok/s | min–max | n clean | disc | completion tokens | vs task 28 |
|---|---|---:|---|---:|---:|---|---:|
| A perception RUNNING (baseline) | count | 23.233 | 23.084 – 23.239 | 3 | 0 | 292,292,292 | -6.8 % |
| A perception RUNNING (baseline) | code | 23.087 | 23.075 – 23.191 | 3 | 0 | 241,241,241 | -7.2 % |
| A perception RUNNING (baseline) | prose | 20.957 | 20.842 – 21.082 | 3 | 1 | 187,187,187 | -15.0 % |
| B perception STOPPED | count | 24.807 | 24.509 – 24.835 | 3 | 0 | 292,292,292 | -0.5 % |
| B perception STOPPED | code | 23.628 | 23.621 – 23.661 | 3 | 0 | 241,241,241 | -5.0 % |
| B perception STOPPED | prose | 23.527 | 23.428 – 23.674 | 3 | 0 | 187,187,187 | -4.6 % |
| C perception RUNNING again | count | 20.081 | 20.059 – 20.161 | 3 | 0 | 292,292,292 | -19.5 % |
| C perception RUNNING again | code | 21.114 | 20.968 – 21.210 | 3 | 0 | 241,241,241 | -15.1 % |
| C perception RUNNING again | prose | 21.008 | 20.854 – 21.150 | 3 | 0 | 187,187,187 | -14.8 % |

| phase | all 9 runs pooled: median | min | max | spread |
|---|---:|---:|---:|---:|
| A perception RUNNING (baseline) | 23.084 | 20.842 | 23.239 | 11.5 % |
| B perception STOPPED | 23.661 | 23.428 | 24.835 | 6.0 % |
| C perception RUNNING again | 20.968 | 20.059 | 21.210 | 5.7 % |

| workload | A on | B off | B−A | C on | B−C |
|---|---:|---:|---:|---:|---:|
| count | 23.233 | 24.807 | +6.8 % | 20.081 | +23.5 % |
| code | 23.087 | 23.628 | +2.3 % | 21.114 | +11.9 % |
| prose | 20.957 | 23.527 | +12.3 % | 21.008 | +12.0 % |
