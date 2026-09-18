### Every run, filed by the perception state true during its own window

- **perception OFF: n = 11 runs, 23.428 – 24.835 tok/s, median 23.661**
- **perception ON : n = 43 runs, 20.059 – 23.239 tok/s, median 21.159**
- runs in the ON set at or above the slowest OFF run: **0** (the two sets DO NOT OVERLAP)
- gap between the fastest ON run and the slowest OFF run: +0.189 tok/s

### Per phase

| phase | perception | workload | p50 | min–max | n | disc | vs task 28 |
|---|---|---|---:|---|---:|---:|---:|
| arm1 | ON | count | 21.159 | 21.158 – 21.410 | 3 | 0 | -15.2 % |
| arm1 | ON | code | 21.237 | 21.093 – 21.438 | 3 | 0 | -14.6 % |
| arm1 | ON | prose | 21.303 | 20.941 – 21.306 | 3 | 0 | -13.6 % |
| A | ON | count | 23.233 | 23.084 – 23.239 | 3 | 0 | -6.8 % |
| A | ON | code | 23.087 | 23.075 – 23.191 | 3 | 0 | -7.2 % |
| A | ON | prose | 20.957 | 20.842 – 21.082 | 3 | 1 | -15.0 % |
| B | OFF | count | 24.807 | 24.509 – 24.835 | 3 | 0 | -0.5 % |
| B | OFF | code | 23.628 | 23.621 – 23.661 | 3 | 0 | -5.0 % |
| B | OFF | prose | 23.527 | 23.428 – 23.674 | 3 | 0 | -4.6 % |
| C | ON | count | 20.081 | 20.059 – 20.161 | 3 | 0 | -19.5 % |
| C | ON | code | 21.114 | 20.968 – 21.210 | 3 | 0 | -15.1 % |
| C | ON | prose | 21.008 | 20.854 – 21.150 | 3 | 0 | -14.8 % |
| D | SPLIT | count | 23.554 | 20.471 – 24.082 | 3 | 0 | -5.6 % |
| D | SPLIT | code | 21.257 | 21.119 – 21.459 | 3 | 0 | -14.6 % |
| D | SPLIT | prose | 21.261 | 20.800 – 21.424 | 3 | 0 | -13.8 % |
| E | ON | count | 21.396 | 21.185 – 21.604 | 3 | 0 | -14.2 % |
| E | ON | code | 21.256 | 20.981 – 21.390 | 3 | 0 | -14.6 % |
| E | ON | prose | 20.951 | 20.924 – 21.041 | 3 | 0 | -15.0 % |

### Phase D run by run (the contaminated phase)

| workload | window end | perception | tok/s |
|---|---|---|---:|
| count | 2026-09-18T04:05:27.163Z | OFF | 24.082 |
| count | 2026-09-18T04:05:44.873Z | OFF | 23.554 |
| count | 2026-09-18T04:06:07.454Z | ON | 20.471 |
| code | 2026-09-18T04:07:06.239Z | ON | 21.257 |
| code | 2026-09-18T04:07:26.468Z | ON | 21.119 |
| code | 2026-09-18T04:07:46.009Z | ON | 21.459 |
| prose | 2026-09-18T04:08:33.607Z | ON | 21.261 |
| prose | 2026-09-18T04:08:53.652Z | ON | 21.424 |
| prose | 2026-09-18T04:09:12.460Z | ON | 20.800 |

### OFF vs task 28, per workload (OFF runs only)

| workload | task 28 | OFF runs today | median OFF | vs task 28 |
|---|---:|---|---:|---:|
| count | 24.941 | 23.554, 24.082, 24.509, 24.807, 24.835 | 24.509 | -1.7 % |
| code | 24.882 | 23.621, 23.628, 23.661 | 23.628 | -5.0 % |
| prose | 24.660 | 23.428, 23.527, 23.674 | 23.527 | -4.6 % |
