# One STT session in this window is mine, not gx10-1's

The socket sampler (`socket_sample.sh`) was started at 11:58:27Z, three minutes
into window 2, at the planning session's request — window 1 showed
`stt-nemo-speech` with "0 lines naming gx10-1" and that was an artefact of
NeMo-Speech.cpp logging no peer address, not of the traffic.

Rather than start it and hope, I verified it captures a WebSocket session by
opening one myself and holding it open for four seconds. It appears in
`sockets.tsv` as:

    2026-09-07T11:58:52Z .. 11:58:55Z   18801  stt  10.0.0.46:41346  established

**That session is this box talking to itself and is not part of the
measurement.** It is distinguishable by peer: gx10-1 is `10.0.0.44`, this box is
`10.0.0.46`. Any analysis of window 2's STT traffic should filter on the peer
address, which is the whole reason the sampler records it.

Recorded here rather than deleted from the data: a row removed by hand is worse
than a row explained, and the file is meant to be the raw record.
