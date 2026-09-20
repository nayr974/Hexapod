"""Task 54 Part C: the mutants the Part C assertions were seen to fail against.

CLAUDE.md: "A new assertion is run once against input that must fail it, and
the failure is in the results beside the pass." This repo produced six checks
that could not fail in one day; the assumption here is that Part C's are the
seventh until each has been seen red.

WHY A PYTEST PLUGIN AND NOT AN EDIT TO THE SOURCE. The brain's unit runs
`uv run brain` from this working tree, so a restart publishes whatever is on
disk at that instant -- "a restart is a publish". A mutation left in
`brain/` or `perception/` for the length of a test run is a half-second
window in which a publish would ship it. Every mutant here is applied to the
already-imported module objects from `pytest_configure`, so the tree on disk
is never touched and `git status` stays clean throughout.

    PYTHONPATH=bench/54/gx10-1/C uv run --with \
        opencv-python-headless==5.0.0.93 pytest -p mutants54 \
        --mutant=M4 tests/rules/test_sev_speech_onset.py

`--mutant=list` prints the table.
"""

from __future__ import annotations

MUTANTS: dict[str, str] = {
    "M1": "the staleness conjunction broken to a disjunction: the writer's "
          "PID always reads GONE, so age alone clears the state",
    "M2": "the PID check inverted: a dead writer reads alive and a live one "
          "reads gone",
    "M3": "the age term removed from the staleness rule: the PID is consulted "
          "at any age",
    "M4": "the abort's attribution removed: `abort()` shuts the socket down "
          "but never marks the call, so the raise is an ordinary failure",
    "M5": "`sev_held` and `sev_aborted` routed through `_append_row` instead "
          "of `_queue_row`",
    "M6": "the onset read neutered: every read at either point answers QUIET",
    "M7": "the end point forced to `first_delta`: the state clears at the "
          "STREAMING row instead of the terminal",
    "M8": "the binding removed: ANY terminal run clears the state, whatever "
          "its trigger, session or birth order",
    "M9": "the ceiling made unreachable: every deadline is a billion seconds "
          "out",
    "M10": "the switch ignored on the brain's side: a disabled writer writes "
           "anyway",
    "M11": "the switch ignored on perception's side: a disabled reader reads "
           "anyway",
    "M12": "the gateway's tap cut: `VoiceSession._note_onset` does nothing",
    "M13": "`on_sent` dropped: the abort's elapsed is measured from the "
           "POST's start, so every regime reads `pre_send`",
    "M14": "the old `SpeechProbe` gate removed at assembly",
    "M15": "the busy flag reversed: the writer publishes `busy: false` on "
           "every onset",
    "M16": "the watcher's reads pooled with the tick's, so `onset_watch_reads` "
           "can never say which thread saw the onset",
    # M17 and M18 are environment mutants and live in `run-mutants.sh`: a
    # decoy live state file, and the conftest redirect switched off.
    "M19": "`OnsetWriter.start()` made a no-op, so a fresh gateway reads "
           "`no_state` instead of `quiet` and the two readings collapse",
    "M20": "a MISSING state file counted as a channel error, which would put "
           "a switched-off feature on perception's fault surface",
    "M21": "the watch period's floor removed, so a zero setting is a spin "
           "loop on a thread that runs while the engine is busy",
    "M22": "`OnsetState.as_row` drops the verdict, so a row cannot say why it "
           "was not busy",
    "M23": "the gate that can only HOLD: every read answers busy, which is "
           "`sev-detector.md` 15.9's silent death",
    "M24": "`aborts_missed` never counted, so a watcher that lost the race "
           "reports nothing",
    "M25": "every raise attributed as an abort, the mirror of M4: a dead "
           "engine reads as a successful cancellation",
}


def pytest_addoption(parser) -> None:
    parser.addoption("--mutant", action="store", default="",
                     help="apply one task 54 Part C mutant; `list` to print them")


def pytest_configure(config) -> None:
    name = (config.getoption("--mutant") or "").strip().upper()
    if not name:
        return
    if name == "LIST":
        import pytest

        for key, why in MUTANTS.items():
            print(f"{key}\t{why}")
        pytest.exit("the mutant table is printed", returncode=0)
    if name not in MUTANTS:
        raise SystemExit(f"unknown mutant {name!r}; try --mutant=list")
    _apply(name)
    print(f"\nMUTANT {name}: {MUTANTS[name]}\n")


def _apply(name: str) -> None:  # noqa: C901 -- one branch per mutant, by design
    import brain.speech_onset as bso
    import perception.sev as sev
    import perception.speech_onset as pso

    if name == "M1":
        pso._pid_alive = lambda pid: False
    elif name == "M2":
        original = pso._pid_alive
        pso._pid_alive = lambda pid: not original(pid)
    elif name == "M3":
        init = pso.OnsetReader.__init__

        def stale_at_any_age(self, *a, **kw):
            init(self, *a, **kw)
            self.stale_s = -1.0
        pso.OnsetReader.__init__ = stale_at_any_age
    elif name == "M4":
        import socket as socketlib

        def unattributed_abort(self) -> bool:
            with self._abort_lock:
                conn, token = self._conn, self._token
                if conn is None or token is None:
                    self.aborts_missed += 1
                    return False
                sock = getattr(conn, "sock", None)
                if sock is None:
                    self.aborts += 1
                    return False
                self.aborts += 1           # and NOT self._aborted_token = token
            try:
                sock.shutdown(socketlib.SHUT_RDWR)
            except OSError:
                return False
            return True
        sev.TierAClient.abort = unattributed_abort
    elif name == "M5":
        sev.SevStage._queue_row = sev.SevStage._append_row
    elif name == "M6":
        def quiet(self, *, watch: bool = False):
            return pso.OnsetState(False, pso.NOT_BUSY_QUIET)
        sev.SevStage._onset_read = quiet
    elif name == "M7":
        init = bso.OnsetWriter.__init__

        def always_first_delta(self, *a, **kw):
            kw["end_point"] = bso.END_FIRST_DELTA
            init(self, *a, **kw)
        bso.OnsetWriter.__init__ = always_first_delta
    elif name == "M8":
        def any_terminal_clears(self, *, run_id, session_id, trigger, state):
            if not self.enabled:
                return
            with self._lock:
                if not self._busy:
                    return
                if bool(getattr(state, "terminal", False)):
                    self._busy = False
                    self._reason = bso.ONSET_REASON_RUN_TERMINAL
                    self.cleared_terminal += 1
                    self._write_locked()
        bso.OnsetWriter.note_run_state = any_terminal_clears
    elif name == "M9":
        init = bso.OnsetWriter.__init__

        def no_ceiling(self, *a, **kw):
            kw["ceiling_s"] = 1e9
            init(self, *a, **kw)
        bso.OnsetWriter.__init__ = no_ceiling
    elif name == "M10":
        init = bso.OnsetWriter.__init__

        def always_enabled(self, *a, **kw):
            kw["enabled"] = True
            init(self, *a, **kw)
        bso.OnsetWriter.__init__ = always_enabled
    elif name == "M11":
        init = pso.OnsetReader.__init__

        def always_enabled(self, *a, **kw):
            kw["enabled"] = True
            init(self, *a, **kw)
        pso.OnsetReader.__init__ = always_enabled
    elif name == "M12":
        import brain.gateway_voice.session as session

        session.VoiceSession._note_onset = \
            lambda self, first_voiced_wall, open_wall: None
    elif name == "M13":
        complete = sev.TierAClient.complete
        sev.TierAClient.complete = \
            lambda self, messages, *, on_sent=None: complete(self, messages)
    elif name == "M14":
        sev.SevStage._speech_busy = lambda self: (False, "", {})
    elif name == "M19":
        bso.OnsetWriter.start = lambda self: None
    elif name == "M20":
        read = pso.OnsetReader.read

        def count_missing_as_error(self):
            state = read(self)
            if state.reason == pso.NOT_BUSY_UNREADABLE:
                with self._lock:
                    self.missing -= 1
                    self.read_errors += 1
            return state
        pso.OnsetReader.read = count_missing_as_error
    elif name == "M21":
        init = sev.SevStage.__init__

        def no_floor(self, *a, **kw):
            init(self, *a, **kw)
            self.onset_watch_s = float(kw.get("onset_watch_s", sev.ONSET_WATCH_S))
        sev.SevStage.__init__ = no_floor
    elif name == "M22":
        as_row = pso.OnsetState.as_row

        def no_reason(self):
            out = as_row(self)
            out.pop(pso.ONSET_REASON, None)
            return out
        pso.OnsetState.as_row = no_reason
    elif name == "M23":
        def always_busy(self, *, watch: bool = False):
            return pso.OnsetState(True, "speech", seq=1, pid=1,
                                  first_voiced_wall=0.0, deadline_wall=9e18)
        sev.SevStage._onset_read = always_busy
    elif name == "M24":
        abort = sev.TierAClient.abort

        def silent_miss(self):
            before = self.aborts_missed
            out = abort(self)
            self.aborts_missed = before
            return out
        sev.TierAClient.abort = silent_miss
    elif name == "M25":
        complete = sev.TierAClient.complete

        def everything_is_an_abort(self, messages, *, on_sent=None):
            try:
                return complete(self, messages, on_sent=on_sent)
            except sev.DescribeAborted:
                raise
            except Exception as exc:
                raise sev.DescribeAborted(f"{type(exc).__name__}: {exc}") from exc
        sev.TierAClient.complete = everything_is_an_abort
    elif name == "M16":
        read = sev.SevStage._onset_read
        sev.SevStage._onset_read = \
            lambda self, *, watch=False: read(self, watch=False)
    elif name == "M15":
        obj = bso.OnsetWriter._object_locked

        def never_busy(self):
            out = obj(self)
            out[bso.ONSET_BUSY] = False
            return out
        bso.OnsetWriter._object_locked = never_busy
