# tests/replay

The replay harness. `REWRITE-PLAN.md` section 8: "Feed recorded `chat.send`
frames, microphone audio, presence events, ledgers and frames through the new
code and compare decisions, not text. This is what makes 'same behaviour'
checkable without a model in the loop."

Comparing decisions rather than text is the point: a model will not reproduce
a string, but the route it was given, the tools it was offered, the floor it
was granted and the turn-end path it took are all checkable.

The recordings are the RRRobot runtime data -- `sessions.db`, the JSONL
ledgers, a day of `state/` snapshots, recorded microphone audio with
transcripts. They live on this box under `~/corpora/rrrobot/` and are **not in
git** (`docs/tasks/07-phase2-box-kickoff.md`, "Ryan's parts"). Point the suite
somewhere else with `uv run pytest --replay-root DIR`; tests here skip when
the corpus is absent.
