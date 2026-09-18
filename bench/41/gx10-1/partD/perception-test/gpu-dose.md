| phase | state | GPU idle util, 12 samples | mean util | idle power W | pooled decode p50 |
|---|---|---|---:|---|---:|
| A | perception ON  (up 1 d 21 h) | 0–7 % | 3.4 % | 14.57–15.68 | 23.084 |
| B | perception OFF (stopped 03:52:42Z) | 2–2 % | 2.0 % | 14.10–15.87 | 23.661 |
| C | perception ON  (restarted 03:57:22Z, 23 s before) | 2–16 % | 9.0 % | 15.07–21.40 | 20.968 |
| D | perception OFF for the first 67 s only | 0–3 % | 0.4 % | 12.32–18.22 | 21.261 |
| E | perception ON  (up 6.6 min, settled) | 0–21 % | 13.0 % | 16.44–19.19 | 21.185 |

Ordered by mean idle GPU utilisation:
    0.4 %  ->  21.261 tok/s   (phase D, perception OFF for the first 67 s only)
    2.0 %  ->  23.661 tok/s   (phase B, perception OFF (stopped 03:52:42Z))
    3.4 %  ->  23.084 tok/s   (phase A, perception ON  (up 1 d 21 h))
    9.0 %  ->  20.968 tok/s   (phase C, perception ON  (restarted 03:57:22Z, 23 s before))
   13.0 %  ->  21.185 tok/s   (phase E, perception ON  (up 6.6 min, settled))
