"""A closed `VocabularyWorker` reads nothing more: its thread is gone when
`close()` returns, and nothing it started logs after its store has closed.

THE DEFECT (the 731+732 FULL derive, gx10-1, `make test-orders` seed
604890293): `test_609_a_music_request_that_meets_a_503.py::
test_an_outage_of_many_polls_logs_one_warning` counted three WARNINGs where it
wanted one. The two strays were `perception.vocabulary: _read_looks failed` and
`_read_standing failed`, `Cannot operate on a closed database`, from the store
double of `test_perception_persist.py::
test_the_deployed_stage_builder_reports_what_it_loaded` -- 472 files earlier.
That test called `build_stages(sink)` and never its `close_all`. Wherever the
object detector builds (gx10-1 has `~/models/hexapod/702b` since 11-30) the
stage starts the vocabulary reader, a daemon thread that polls its store every
`POLL_S` (60 s) for the rest of the session. So every minute it logged two
WARNINGs into whatever test was running. And `close()` only set the stop flag:
a pass already in flight ran on against a store its owner had closed.

Pre-existing: the same leak reproduces on origin/main 148346f34, without 731.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import pytest
from perception.faces_stage import FrameFaces

from perception import vocabulary as voc

LOG = "perception.vocabulary"


class _Cache:
    def missing(self, names):
        return []

    def __len__(self) -> int:
        return 0


class _GatedStore:
    """A store whose first `query` holds until released, then can be closed."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.closed = False

    def _check(self) -> None:
        if self.closed:
            raise RuntimeError("Cannot operate on a closed database.")

    def query(self, table, where=None, order=None, limit=None):
        self._check()
        if not self.entered.is_set():
            self.entered.set()
            self.release.wait(0.5)
        return []

    def get(self, table, key):
        self._check()
        return None


def _warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if r.name == LOG and r.levelno >= logging.WARNING]


def test_close_returns_with_the_reader_thread_gone():
    """RED before the fix: `close()` set the flag and returned while a pass was
    still inside its store read, so the thread outlived the close."""
    store = _GatedStore()
    worker = voc.VocabularyWorker(store, _Cache(), poll_s=60.0)
    worker.start()
    assert store.entered.wait(5.0), "the first pass reached the store"
    worker.close()
    assert not worker._thread.is_alive(), "the reader outlived its close()"


def test_a_pass_in_flight_does_not_read_a_store_closed_after_close(caplog):
    """RED before the fix: the in-flight pass went on to `_read_standing`
    against the store its owner had closed, and logged a WARNING from a stage
    that had already stopped."""
    caplog.set_level(logging.INFO, logger=LOG)
    store = _GatedStore()
    worker = voc.VocabularyWorker(store, _Cache(), poll_s=60.0)
    worker.start()
    assert store.entered.wait(5.0)
    worker.close()
    store.closed = True
    store.release.set()
    time.sleep(0.6)
    assert _warnings(caplog) == []


class _StubDetector:
    """A detector that takes a list, as the 702b graph does, without a model."""

    takes_vocabulary = True

    def __init__(self, *a, **k) -> None:
        self.onnx_path = Path("/nonexistent/stub.onnx")
        self.classes = ["cup", "chair"]
        self._feats = None
        self.runtime_attempts = ["stub"]

    def describe(self) -> dict:
        return {"stub": True}

    def close(self) -> None:
        pass


class _StubFaceStage:
    def __init__(self, **kw) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def stages(self):
        return []

    def describe(self):
        return {}

    def close(self):
        pass


class _Sink:
    """The four legs `perception` writes through; `closed` is the store's end."""

    def __init__(self) -> None:
        self.closed = False

    def _check(self) -> None:
        if self.closed:
            raise RuntimeError("Cannot operate on a closed database.")

    def append(self, value, *, writer: str) -> None:
        self._check()

    def set(self, table, key, value, *, writer: str) -> None:
        self._check()

    def get(self, table, key):
        self._check()
        return None

    def query(self, table, where=None, order=None, limit=None):
        self._check()
        return []


def _readers() -> set[threading.Thread]:
    return {t for t in threading.enumerate()
            if t.name == "perception-vocabulary" and t.is_alive()}


def test_the_deployed_stages_close_takes_the_reader_with_it(monkeypatch, caplog):
    """`build_stages` on a box whose detector takes a list starts the reader,
    and its `close_all` stops it: none of this build's readers is alive after,
    and a later pass cannot reach the closed store."""
    from perception import tick as tick_mod

    monkeypatch.setattr("perception.objects.ObjectDetector", _StubDetector)
    monkeypatch.setattr("perception.faces_stage.FaceStage", _StubFaceStage)
    caplog.set_level(logging.INFO, logger=LOG)
    before = _readers()
    sink = _Sink()
    _stages, info, close_all, _save = tick_mod.build_stages(sink)
    try:
        started = _readers() - before
        assert started, "the stub detector takes a list, so the reader started"
    finally:
        close_all()
    sink.closed = True
    assert not {t for t in started if t.is_alive()}, "a reader outlived close_all"
    assert _warnings(caplog) == []


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
