"""The console fixture chain, shared by every console contract module.

`test_console_api.py` built `store` -> `hub` -> `app` -> `client` for task 13.
Task 23 added a second module against the same app, and importing the fixture
functions into it made every test that took one a ruff F811: a parameter named
`client` redefines an imported `client`. A conftest is where pytest expects
fixtures used by more than one module, so they are re-exported here once and
neither module imports them.
"""

from __future__ import annotations

from .test_console_api import (  # noqa: F401 - re-exported as fixtures
    app,
    client,
    hub,
    seeded,
    store,
    systemctl,
)
