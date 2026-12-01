#!/usr/bin/env python3
"""Brief 725: the backlog of questions he has answered, judged by 725's rules.

His voice and web turns on the robot's session since the oldest open question
was born, oldest first, each judged as the live judgement now judges an
exchange (`brain.mind_loop.curiosity_answers.AnswerJudge`): the line before
his turn booked against what it asked, the rows it voiced shown first, the
open rows nearest in meaning beside them, a request of his answering nothing.

DRY RUN IS THE DEFAULT: the store is opened read-only, every vector is held
in this process, and nothing is written -- not a booking, a mint, a close nor
a ledger row (the gateway's own call rows go nowhere). It prints the counts
and every closing it WOULD make, each with his words, his turn and (725c)
the judgement's statement, a row it would mint as `(minted)`; a row is
counted once, at the first turn that closes it. BRIEF 725c: the picks the
rule refused are listed too (`refused`, once per key at its first turn) and
counted by reason (`refused_by_why`). `--apply` runs the same turns through the live path (`judge`,
ledger pass `backlog`): bookings, mints, closes and their facts, as the hook.

The tiers' addresses come from the brain's env file, read by the brain's own
non-executing parser (`brain.app.load_env_file`); nothing from it is printed.

IT YIELDS TO THE VOICE (decision 216), as every ambient Tier B caller does.
Its calls go at the ambient priority (`curiosity_answers.PRIORITY` 1, the
gateway's `AMBIENT_PRIORITY`), each inside a deferrable scope. This process is
not the brain, so it cannot see the brain's `SpeechHold`; it reads the one
channel the brain PUBLISHES for other processes: the speech-onset file
(`brain.speech_onset.OnsetWriter`, `$XDG_RUNTIME_DIR/hexapod/speech-onset.json`
or `BRAIN_SPEECH_ONSET_PATH`), through perception's reader
(`perception.speech_onset.OnsetReader`), on a worker thread, never the loop.
Its `busy` is his voice onset and its `reply_coming` is 598's reply hold (a
reply certain, until its last audio): the same two the scene gist yields to
(600). `VoiceYield`: no call STARTS while either is up; a call in flight when
either rises is ABANDONED (`ModelGateway.abort_deferrable`, which closes the
request) and issued again once both are down, however long that takes. A file
that cannot be read at the start is refused: run without the yield, a
backlog would take the GPU from the voice.

USAGE
    tools/answer_backlog_725.py [--db PATH] [--env-file PATH] [--limit N]
                                [--apply] [--out FILE]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

DB = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = pathlib.Path.home() / ".config/hexapod/brain.env"


#: How often the onset file is read while a call is in flight or waiting:
#: the scene gist's own watch interval order (`gist.ONSET_WATCH_S`).
POLL_S = 0.2


class VoiceYield:
    """BRIEF 725: the backlog's Tier B calls yield to the voice. `reader` is
    an `OnsetReader` (or a double with `read()` -> `.busy`, `.reply_coming`);
    `gateway` has `abort_deferrable`. Counts what it waited and abandoned."""

    def __init__(self, gateway, reader, *, poll_s: float = POLL_S) -> None:
        self.gateway = gateway
        self.reader = reader
        self.poll_s = float(poll_s)
        self.waits = 0
        self.abandoned = 0
        self.calls = 0

    async def busy(self) -> bool:
        state = await asyncio.to_thread(self.reader.read)
        return bool(getattr(state, "busy", False) or getattr(state, "reply_coming", ()))

    async def clear(self) -> None:
        """Wait until he is not speaking and no reply is coming."""
        while await self.busy():
            self.waits += 1
            await asyncio.sleep(self.poll_s)

    async def call(self, make):
        """`make()` is the call's coroutine, made afresh each issue."""
        from brain.gateway import AmbientAborted, deferrable

        while True:
            await self.clear()
            self.calls += 1
            abandoned = False
            with deferrable.deferrable("curiosity_answer.backlog", nested=True):
                task = asyncio.ensure_future(make())
                while True:
                    done, _ = await asyncio.wait({task}, timeout=self.poll_s)
                    if done:
                        break
                    if not abandoned and await self.busy():
                        #: The voice needs the GPU: the call is closed, and
                        #: asked again once the voice is done.
                        abandoned = True
                        self.gateway.abort_deferrable(reason="voice")
                        task.cancel()
                try:
                    result = task.result()
                except (AmbientAborted, asyncio.CancelledError):
                    if not abandoned:
                        raise
                    result = None
            if not abandoned:
                return result
            self.abandoned += 1


def onset_reader(env: dict):
    """The reader of the file the brain's onset writer keeps, at the path
    that writer resolves (its env name first)."""
    from brain.speech_onset import PATH_ENV, default_state_path
    from perception.speech_onset import OnsetReader

    return OnsetReader(env.get(PATH_ENV) or default_state_path())


def gateway(env_file: pathlib.Path):
    from brain.app import Config, load_env_file
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.gateway.embed import default_embedder

    env = load_env_file(env_file)
    env.update(os.environ)
    cfg = Config.from_env(env)
    return ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url=cfg.tier_a_url or cfg.tier_b_url,
                         served_model_name=cfg.tier_a_model),
            b=TierConfig(base_url=cfg.tier_b_url, served_model_name=cfg.tier_b_model,
                         api_key=cfg.tier_b_key)),
        embedder=default_embedder()), cfg.session_id or "reachy", env


async def run(args: argparse.Namespace) -> dict:
    from brain.mind_loop.curiosity_answers import AnswerJudge
    from brain.store import Store

    gw, session, env = gateway(pathlib.Path(args.env_file).expanduser())
    reader = onset_reader(env)
    from perception.speech_onset import NOT_BUSY_UNREADABLE

    if reader.read().reason == NOT_BUSY_UNREADABLE:
        raise SystemExit(f"the brain's speech-onset file {reader.path} cannot be read: "
                         "refused, a backlog that cannot see the voice does not run")
    voice = VoiceYield(gw, reader)
    opener = Store.open if args.apply else Store.open_read_only
    with opener(args.db) as store:
        judge = AnswerJudge(store, gw, hold=lambda: None, session_id=session,
                            yielding=voice)
        t0 = time.monotonic()
        report = await judge.backlog(apply=args.apply, upto=args.upto)
        report["seconds"] = round(time.monotonic() - t0, 1)
        report["dry_run"] = not args.apply
        report["counters"] = judge.health()
        report["voice"] = {"calls": voice.calls, "waits": voice.waits,
                           "abandoned": voice.abandoned, "onset_file": reader.path}
    return report


def refused_by_why(report: dict) -> dict[str, int]:
    """BRIEF 725c: the dry run's refused picks counted by reason (a reason's
    detail after its colon, the words not his, is left out of the count)."""
    out: dict[str, int] = {}
    for r in report.get("refused") or ():
        why = str(r.get("why") or "").split(":", 1)[0]
        out[why] = out.get(why, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env-file", default=str(ENV_FILE))
    ap.add_argument("--upto", type=int, default=None, help="his last turn id to judge")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--out", default="", help="also write the report here")
    args = ap.parse_args(argv)
    report = asyncio.run(run(args))
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8")
    summary = {k: report[k] for k in ("dry_run", "turns", "judged", "mints", "requests",
                                       "errors", "seconds")}
    summary["closes"] = len(report["closes"])
    summary["settles"] = len(report["settles"])
    summary["refused"] = len(report.get("refused") or ())
    summary["refused_by_why"] = refused_by_why(report)
    print(json.dumps(summary))
    for c in report["closes"][:20]:
        print(json.dumps(c, ensure_ascii=False))
    #: BRIEF 725d: each failed call, its turn and cause (secrets redacted).
    for e in report.get("error_rows") or ():
        print(json.dumps(e, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
