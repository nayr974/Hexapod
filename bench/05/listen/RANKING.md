# Ryan's ranking of the task 05 listening set

Given 2026-09-05 after listening to all four folders. This is the column
the brief left blank for Ryan; it decides the engine together with the
measured columns in `bench/05/runs/TABLE.md`. Ryan's words, verbatim.

| rank | engine | Ryan's assessment |
|---|---|---|
| 1 | `fish_omni` (Fish s2-pro on vLLM-Omni) | Highest quality, most consistent. |
| 2 | `qwen3_tts` (Qwen3-TTS 1.7B) | Excellent quality, voice characteristics inconsistent from generation to generation. |
| 3 | `kokoro` | Overall excellent, less emotive, does not have the cloning. |
| 4 | `cosyvoice` (CosyVoice 3, 0.5B) | Acceptable quality, samples have some noticeable low fidelity and noise at times. |

Planning-side note, not Ryan's words: read with the measured columns, the
top-ranked engine is the one that ran at about half real time on this box in
Part C, and the second-ranked one has the best first-audio latency but varied
its voice between generations on the vLLM-Omni serving path.
