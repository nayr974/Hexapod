"""The console API's one error shape, and the exception that carries it.

`docs/contracts/console-api.md`, Transport and auth: "JSON bodies and
responses; errors are `{ "error": { "code", "message", "detail" } }` with the
HTTP status matching `code`."

`code` is therefore the HTTP status as an integer, and the response status is
the same number -- that is what "matching" means and it is the only reading
that does not need a second table mapping names to statuses. Anything a caller
needs beyond the sentence in `message` goes in `detail`, which is a JSON object
or `null`: the knob bounds, the unit that must be restarted, the reason a
perception route cannot answer yet.

Nothing in `detail` is ever a secret. The console token never appears in a
message or a detail, and neither does anything from
`~/.config/hexapod/integrations.env`: the integration status this API serves is
already sanitised on the way into the store (`docs/contracts/console-api.md`,
Integration status).
"""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse
from starlette.requests import Request


class ConsoleError(Exception):
    """One HTTP failure, rendered as the contract's error envelope."""

    def __init__(self, status: int, message: str, detail: Any = None) -> None:
        super().__init__(message)
        self.status = int(status)
        self.message = message
        self.detail = detail

    def body(self) -> dict[str, Any]:
        return {"error": {"code": self.status, "message": self.message, "detail": self.detail}}

    def response(self) -> JSONResponse:
        response = JSONResponse(self.body(), status_code=self.status)
        if self.status == 401:
            # RFC 9110 15.5.2: a 401 names the scheme the client should use.
            # The realm is a constant and carries no secret.
            response.headers["WWW-Authenticate"] = 'Bearer realm="hexapod-console"'
        return response


async def console_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Installed on the app by `mount_console`, so every console route agrees."""
    assert isinstance(exc, ConsoleError)
    return exc.response()


__all__ = ["ConsoleError", "console_error_handler"]
