| window | s | NIC 0 rcv GB | NIC 0 xmit GB | NIC 1 rcv GB | NIC 1 xmit GB | total GB | mean Gb/s | NIC split |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| idle, no client traffic (07:46:42-07:47:42Z) | 60 | 0.00 | 0.00 | 0.00 | 0.00 | **0.00** | 0.00 | n/a |
| E.2 decode-bench + TTFT streams (07:31:02-07:34:50Z) | 228 | 10.87 | 10.87 | 10.83 | 10.83 | **43.39** | 1.52 | 50.1 / 49.9 % |
| E.3 pass 1 (C1-C6, rounds 1) (07:34:50-07:38:57Z) | 247 | 13.08 | 13.08 | 13.02 | 13.02 | **52.19** | 1.69 | 50.1 / 49.9 % |
| E.4 30k prompt (+ 3 /tokenize calls) (07:38:57-07:39:47Z) | 50 | 11.46 | 11.46 | 11.45 | 11.45 | **45.82** | 7.33 | 50.0 / 50.0 % |
| E.3 pass 2 (C1-C6, rounds 2) (07:39:47-07:46:08Z) | 381 | 26.62 | 26.62 | 26.51 | 26.51 | **106.26** | 2.23 | 50.1 / 49.9 % |

E.2 decode-bench + TTFT streams          rcv/xmit asymmetry NIC0 0.0003 %  NIC1 0.0004 %
E.3 pass 1 (C1-C6, rounds 1)             rcv/xmit asymmetry NIC0 0.0018 %  NIC1 0.0016 %
E.4 30k prompt (+ 3 /tokenize calls)     rcv/xmit asymmetry NIC0 0.0017 %  NIC1 0.0020 %
E.3 pass 2 (C1-C6, rounds 2)             rcv/xmit asymmetry NIC0 0.0008 %  NIC1 0.0010 %
