"""The voice token must never reach a log file in clear text.

`bench/09/partD/03-verify.txt` FINDING 1: `~/.local/state/hexapod/log/brain.log`
recorded the robot's `CORTEX_AUTH_TOKEN` on every WebSocket handshake, because
uvicorn prints the request line verbatim and the voice contract's second auth
carrier is `?token=<token>` (`docs/contracts/voice-protocol-v1.md` section 1,
"Auth carrier"). `brain.app.install_token_masking` is the fix; these tests are
the record that it holds for the exact records uvicorn emits.

Two uvicorn details are load-bearing here and are asserted rather than assumed:
the WebSocket line is a `%s` template, so the token arrives in `record.args`
and not in `record.msg`; and it is logged through **`uvicorn.error`**, not
`uvicorn.access` (`uvicorn/protocols/websockets/websockets_impl.py:281`), which
is why `serve()`'s `access_log=False` never suppressed it.
"""

from __future__ import annotations

import io
import logging

import pytest
from brain.app import (
    MASKED_LOGGERS,
    TokenMaskingFilter,
    install_token_masking,
    mask_secrets,
)

#: The real shape of the line in `brain.log`, uvicorn's own template.
UVICORN_WS_TEMPLATE = '%s - "WebSocket %s" [accepted]'
SECRET = "abc"


@pytest.fixture
def captured():
    """A root handler with the masking filter over it, then undo it all.

    The uvicorn loggers are reset first because another test in the suite may
    have built a `uvicorn.Config`, whose constructor runs uvicorn's own
    `dictConfig`: that leaves `uvicorn.error` with its own handler and
    `propagate = False`. The deployed brain re-installs the mask after exactly
    that (`brain.app.serve`); here the loggers are put back to a plain
    propagating state so the assertions are about the filter and nothing else.
    """
    names = (*MASKED_LOGGERS, "")
    saved = {
        name: (
            logging.getLogger(name).propagate,
            list(logging.getLogger(name).handlers),
            list(logging.getLogger(name).filters),
            logging.getLogger(name).level,
        )
        for name in names
    }
    for name in MASKED_LOGGERS:
        logger = logging.getLogger(name)
        logger.propagate = True
        logger.handlers = []
        logger.setLevel(logging.NOTSET)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    install_token_masking()
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        for name, (propagate, handlers, filters, level) in saved.items():
            logger = logging.getLogger(name)
            logger.propagate = propagate
            logger.handlers = handlers
            logger.filters = filters
            logger.setLevel(level)


@pytest.mark.parametrize("logger_name", ["uvicorn.access", "uvicorn.error"])
def test_a_uvicorn_websocket_record_is_masked(captured, logger_name: str) -> None:
    """The finding's own line, formatted through a handler, comes out masked."""
    logging.getLogger(logger_name).info(
        UVICORN_WS_TEMPLATE, "10.0.0.42:55110", f"/v1/realtime?token={SECRET}"
    )
    out = captured.getvalue()
    assert SECRET not in out
    assert "?token=<masked>" in out
    assert "/v1/realtime" in out and "10.0.0.42:55110" in out


def test_a_403_line_and_a_session_query_survive_masking(captured) -> None:
    """Everything but the value is kept: the path, the session, the status."""
    logging.getLogger("uvicorn.error").info(
        '%s - "WebSocket %s" 403',
        "10.0.0.42:55094",
        f"/v1/realtime?session=reachy&token={SECRET}&drive=1",
    )
    out = captured.getvalue()
    assert SECRET not in out
    assert "?session=reachy&token=<masked>&drive=1" in out
    assert out.rstrip().endswith('" 403')


def test_a_token_already_in_the_message_is_masked(captured) -> None:
    """A preformatted message, with no args at all."""
    logging.getLogger("uvicorn.error").info(f"connect ws://x/v1/realtime?token={SECRET}")
    assert SECRET not in captured.getvalue()
    assert "token=<masked>" in captured.getvalue()


def test_a_token_split_across_template_and_arg_is_masked(captured) -> None:
    """`"...?token=%s"` puts the value in an arg carrying no `token=` itself."""
    logging.getLogger("uvicorn.error").info("dialing /v1/realtime?token=%s now", SECRET)
    out = captured.getvalue()
    assert SECRET not in out
    assert "token=<masked> now" in out


def test_the_bearer_carrier_is_masked_too(captured) -> None:
    """Contract 1's first carrier is a secret in the same words."""
    logging.getLogger("uvicorn.error").info("headers: {'authorization': 'Bearer %s'}", SECRET)
    assert SECRET not in captured.getvalue()
    assert "Bearer <masked>" in captured.getvalue()


def test_records_without_a_token_are_untouched(captured) -> None:
    """The filter is a rewrite, not a drop, and it leaves ordinary lines alone."""
    logging.getLogger("uvicorn.error").info("voice: socket open on session %s", "reachy")
    assert "voice: socket open on session reachy" in captured.getvalue()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("?token=s3cret", "?token=<masked>"),
        ("token=s3cret&drive=1", "token=<masked>&drive=1"),
        (
            '"WebSocket /v1/realtime?token=s3cret" 403',
            '"WebSocket /v1/realtime?token=<masked>" 403',
        ),
        ("Token=S3CRET", "Token=<masked>"),
        ("Authorization: Bearer s3cret", "Authorization: Bearer <masked>"),
        ("no secret here", "no secret here"),
        ("token=", "token="),
    ],
)
def test_mask_secrets_table(text: str, expected: str) -> None:
    assert mask_secrets(text) == expected


def test_install_is_idempotent(captured) -> None:
    """`main()` installs once, but a second call must not stack filters."""
    first = install_token_masking()
    second = install_token_masking()
    assert first is second
    for name in (*MASKED_LOGGERS, ""):
        maskers = [f for f in logging.getLogger(name).filters if isinstance(f, TokenMaskingFilter)]
        assert len(maskers) == 1
