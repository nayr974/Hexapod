# Part F: paced vs unpaced, the 20-file VOiCES subset

For each engine: the final transcript of the same 20 utterances from the **paced** run (`--gap 1.0`, wall-clock chunk pacing, the Part C regime) and from the **unpaced** full-VOiCES run (`--no-pace --gap 0`), compared after `bench/04/wer.py`'s normalisation. 0 mismatches means the unpaced WER is the paced WER.

ids: `/home/ryan/Repos/Hexapod/bench/04/runs/partF/voices-subset20.ids` (20)

| engine | ids compared | identical | mismatched | verdict |
|---|---:|---:|---:|---|
| `parakeet_stream` | 20 | 20 | 0 | identical — unpaced WER is valid |
| `nemo_speech_stream` | 20 | 20 | 0 | identical — unpaced WER is valid |
| `nemo` | 20 | 20 | 0 | identical — unpaced WER is valid |

**All three streaming engines transcribe the subset identically paced and unpaced.**
