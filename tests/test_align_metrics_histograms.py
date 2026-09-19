"""TASK 49 PART C: the histogram that was fetched twice and thrown away.

Part C found `/metrics` scraped six times inside a five-second stall, two of
those scrapes bracketing a whole request's TTFT, and
`vllm:time_to_first_token_seconds` fetched twice and discarded at the point of
reading -- `context/align.prefix_cache_totals` matched exactly two counter
names and dropped the rest of the body. The answer to "was the time inside the
engine or before it" was in our hands, twice.

The fix keeps what is already being fetched. These three tests are the ones
that fail before it and pass after:

1. a scrape returns the histogram's sum and count, from a **real captured**
   `/metrics` body (`tests/data/vllm_metrics_18300.txt`, one live scrape of
   gx10-1's Tier A on 2026-09-19, also kept at
   `bench/49/gx10-1/align/metrics-capture.txt`) -- there is no live scrape in
   this file;
2. the existing callers' return shape is unchanged -- `prefix_cache_totals`
   still answers `(queries, hits)` or `None`, over exactly ONE GET;
3. a body with no histogram does not raise, and alignment proceeds.
"""

from __future__ import annotations

import pathlib
from typing import Any

import pytest

from brain.context import align

BODY = (pathlib.Path(__file__).parent / "data" / "vllm_metrics_18300.txt").read_text()

#: What the captured page says, read off it by hand once.
TTFT_SUM = 9969.41342163086
TTFT_COUNT = 4746.0
QUEUE_SUM = 2.783392127719708
QUEUE_COUNT = 4271.0


class _Client:
    """A stub `httpx.Client` serving one body and counting its GETs.

    The real parse runs, so the exact-name match is exercised, not faked.
    """

    body = ""
    calls = 0
    urls: list[str] = []

    def __init__(self, *a: Any, **kw: Any) -> None:
        pass

    def __enter__(self) -> "_Client":
        return self

    def __exit__(self, *a: Any) -> bool:
        return False

    def get(self, url: str) -> Any:
        _Client.calls += 1
        _Client.urls.append(url)
        return self

    @property
    def text(self) -> str:
        return _Client.body

    def raise_for_status(self) -> None:
        return None


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch):
    import httpx

    def _serve(body: str) -> type[_Client]:
        _Client.body = body
        _Client.calls = 0
        _Client.urls = []
        monkeypatch.setattr(httpx, "Client", _Client)
        return _Client

    return _serve


# -- 1. the histogram survives the scrape ---------------------------------

def test_scrape_keeps_ttft_sum_and_count(serve) -> None:
    """The engine's own TTFT, off the body the counters already cost us."""
    client = serve(BODY)
    totals = align.metrics_totals("http://tier-a.test/v1")
    assert totals is not None
    assert client.calls == 1, "the body is already on the wire; do not fetch it twice"
    assert client.urls == ["http://tier-a.test/metrics"]

    ttft = totals.histogram(align.TTFT_HISTOGRAM)
    assert ttft is not None, "a reader whose key has no writer is a test failure"
    assert ttft.sum == pytest.approx(TTFT_SUM)
    assert ttft.count == pytest.approx(TTFT_COUNT)
    assert ttft.mean == pytest.approx(TTFT_SUM / TTFT_COUNT)

    queue = totals.histogram(align.QUEUE_TIME_HISTOGRAM)
    assert queue is not None
    assert queue.sum == pytest.approx(QUEUE_SUM)
    assert queue.count == pytest.approx(QUEUE_COUNT)

    # Part C's question, answerable now: engine time vs front-end time.
    assert queue.mean is not None and ttft.mean is not None
    assert queue.mean < ttft.mean


def test_created_gauge_is_not_read_as_the_sum(serve) -> None:
    """`vllm:time_to_first_token_seconds_created` shares the prefix and is a
    gauge of a UNIX time. A prefix match would report 1.79e+09 seconds."""
    serve(BODY)
    totals = align.metrics_totals("http://tier-a.test/v1")
    assert totals is not None
    ttft = totals.histogram(align.TTFT_HISTOGRAM)
    assert ttft is not None and ttft.sum == pytest.approx(TTFT_SUM)
    assert align.TTFT_HISTOGRAM + "_created" not in totals.histograms
    assert "vllm:time_to_first_token_seconds_bucket" not in totals.histograms


# -- 2. the existing callers are unchanged --------------------------------

def test_prefix_cache_totals_shape_is_unchanged(serve) -> None:
    """`app._prefix_cache_totals` and `warm_loop._counters_now` both take this
    exact `(queries, hits)` tuple and nothing else."""
    client = serve(BODY)
    got = align.prefix_cache_totals("http://tier-a.test/v1")
    assert isinstance(got, tuple) and len(got) == 2
    queries, hits = got
    assert isinstance(queries, float) and isinstance(hits, float)
    assert client.calls == 1, "the counters must still cost exactly one GET"

    parsed = align.parse_metrics_totals(BODY)
    assert got == parsed.counters


def test_prefix_cache_totals_still_none_when_a_counter_is_absent(serve) -> None:
    """Absent is `None`, never a zero -- the task 46 contract, intact."""
    serve("vllm:prefix_cache_queries_total 10.0\nvllm:num_requests_running 0.0\n")
    assert align.prefix_cache_totals("http://tier-a.test/v1") is None


def test_prefix_cache_totals_still_none_when_the_engine_is_down(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    class _Dead(_Client):
        def get(self, url: str) -> Any:
            raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "Client", _Dead)
    assert align.prefix_cache_totals("http://tier-a.test/v1") is None
    assert align.metrics_totals("http://tier-a.test/v1") is None


# -- 3. a missing histogram does not raise --------------------------------

def test_body_without_the_histogram_does_not_raise(serve) -> None:
    """An engine that answers but publishes no TTFT still yields counters."""
    serve("\n".join([
        "# TYPE vllm:prefix_cache_queries_total counter",
        "vllm:prefix_cache_queries_total 7.0",
        "vllm:prefix_cache_hits_total 3.0",
        "",
    ]))
    totals = align.metrics_totals("http://tier-a.test/v1")
    assert totals is not None
    assert totals.counters == (7.0, 3.0)
    assert totals.histograms == {}
    assert totals.histogram(align.TTFT_HISTOGRAM) is None


@pytest.mark.parametrize("body", [
    "",
    "<html><body>502 Bad Gateway</body></html>",
    "vllm:time_to_first_token_seconds_sum{engine=\"0\"} 1.5\n",   # sum, no count
    "vllm:time_to_first_token_seconds_count{engine=\"0\"} 4.0\n",  # count, no sum
    "vllm:time_to_first_token_seconds_sum{engine=\"0\"} not-a-number\n"
    "vllm:time_to_first_token_seconds_count{engine=\"0\"} 4.0\n",
    "vllm:time_to_first_token_seconds_sum",                        # truncated mid-line
])
def test_malformed_bodies_parse_soft(body: str) -> None:
    """Alignment is on the startup path; a raise there is an outage.

    A half-series is dropped, not reported: a sum with no count is a number
    with no divisor.
    """
    totals = align.parse_metrics_totals(body)
    assert totals.counters is None
    assert totals.histograms == {}


def test_alignment_still_proceeds_when_the_histogram_is_missing(serve) -> None:
    """The startup path itself: `block_size_from_metrics` reads the same page
    and is unaffected by the histogram being absent from it."""
    serve("\n".join([
        'vllm:cache_config_info{block_size="1568",cache_dtype="fp8"} 1.0',
        "vllm:prefix_cache_queries_total 1.0",
        "vllm:prefix_cache_hits_total 1.0",
        "",
    ]))
    resolved = align.block_size_from_metrics("http://tier-a.test/v1")
    assert resolved is not None and resolved[0] == 1568


def test_zero_observations_mean_is_none_not_a_division(serve) -> None:
    """A fresh engine: the histogram exists and nothing has been observed."""
    serve("\n".join([
        "vllm:time_to_first_token_seconds_sum 0.0",
        "vllm:time_to_first_token_seconds_count 0.0",
        "",
    ]))
    totals = align.metrics_totals("http://tier-a.test/v1")
    assert totals is not None
    ttft = totals.histogram(align.TTFT_HISTOGRAM)
    assert ttft is not None and ttft.count == 0.0
    assert ttft.mean is None
