"""`~/.config/hexapod/integrations.env`, read the way `brain.env` is read.

Task 12 Part D.1: Home Assistant is "real if `HA_URL` and `HA_TOKEN` exist in
`~/.config/hexapod/integrations.env` (600, never printed)". The same file
carries `ROON_CORE` and `BRIEFING_SOURCES`.

Three rules, and they are the whole module:

1. **One parser.** `brain.app.load_env_file` is the `KEY=value` reader the
   brain already uses for `brain.env`, and it is deliberately not
   `python-dotenv` because systemd's `EnvironmentFile=` has no interpolation
   either. This file is read by the same function. It is imported lazily to
   keep the import graph one-way -- `brain.app` builds integrations, not the
   other way round.
2. **Never printed.** Nothing in this package logs a value. `describe()` is
   the only thing that renders anything about the file, and it renders key
   names and the words `set` / `absent`, never a character of a value. The
   log filter (`brain.app.install_token_masking`) is a second line of
   defence, not the first.
3. **Mode is checked, not enforced.** A file that is not 0600 is a warning
   with its mode in it, because the brief says 600 and a token in a
   world-readable file is worth one line in the log. The brain does not
   chmod a file it did not create.

The process environment wins over the file, exactly as `brain.app.config_from`
has it (`env.update(os.environ)`): the deployed unit may carry a key, and a
test may set one, without editing the file.
"""

from __future__ import annotations

import logging
import os
import pathlib
import stat
from typing import Any

log = logging.getLogger("brain.integrations")

#: Task 12 Part D. `BRAIN_INTEGRATIONS_ENV` overrides it.
DEFAULT_INTEGRATIONS_ENV = "~/.config/hexapod/integrations.env"

#: The keys this slice reads. Named here so `describe()` can say which are
#: present without a caller passing a list, and so the env example and the
#: contract have one source.
KEYS = ("HA_URL", "HA_TOKEN", "ROON_CORE", "ROON_TOKEN_FILE",
        "ROON_VOLUME_CAP", "BRIEFING_SOURCES")

#: What the brief asks the file to be.
WANTED_MODE = 0o600


class IntegrationEnv:
    """The file's values under the process environment. Values never logged."""

    def __init__(
        self,
        values: dict[str, str],
        *,
        path: pathlib.Path | None = None,
        exists: bool = False,
        mode: int | None = None,
    ) -> None:
        self._values = values
        self.path = path
        self.exists = exists
        self.mode = mode

    # `get` and `__contains__` only: there is no way to iterate the values, so
    # a stray `log.info("%s", env)` cannot print a token.
    def get(self, key: str, default: str | None = None) -> str | None:
        value = self._values.get(key)
        if value is None or not value.strip():
            return default
        return value.strip()

    def __contains__(self, key: object) -> bool:
        return self.get(str(key)) is not None

    def __repr__(self) -> str:  # pragma: no cover - defensive, not decorative
        return f"<IntegrationEnv {self.path} {self.describe()}>"

    def describe(self) -> str:
        """`HA_URL=set HA_TOKEN=absent ...`. Key names and two words."""
        return " ".join(f"{key}={'set' if key in self else 'absent'}" for key in KEYS)


def load_integration_env(
    path: str | os.PathLike[str] | None = None,
    *,
    environ: dict[str, str] | None = None,
) -> IntegrationEnv:
    """Read the file if it is there; the environment wins. Never raises."""
    from ..app import load_env_file  # lazy: brain.app is the caller, not a dep

    file = pathlib.Path(path or DEFAULT_INTEGRATIONS_ENV).expanduser()
    values: dict[str, str] = {}
    exists = False
    mode: int | None = None
    try:
        info = file.stat()
    except OSError:
        pass
    else:
        exists = True
        mode = stat.S_IMODE(info.st_mode)
        values.update(load_env_file(file))
        if mode != WANTED_MODE:
            log.warning(
                "integrations: %s is mode %o, not %o; it holds tokens "
                "(task 12 Part D). Nothing was read into a log line.",
                file, mode, WANTED_MODE,
            )
    env = dict(environ if environ is not None else os.environ)
    for key in KEYS:
        if env.get(key):
            values[key] = env[key]
    loaded = IntegrationEnv(values, path=file, exists=exists, mode=mode)
    log.info(
        "integrations: credentials %s (%s): %s",
        "from " + str(file) if exists else "absent (" + str(file) + " does not exist)",
        f"mode {mode:o}" if mode is not None else "no file",
        loaded.describe(),
    )
    return loaded


def env_health(env: IntegrationEnv) -> dict[str, Any]:
    """What `/health` may say about the file: never a value."""
    return {
        "path": str(env.path) if env.path else None,
        "exists": env.exists,
        "mode": f"{env.mode:o}" if env.mode is not None else None,
        "keys": {key: (key in env) for key in KEYS},
    }


__all__ = [
    "DEFAULT_INTEGRATIONS_ENV",
    "KEYS",
    "WANTED_MODE",
    "IntegrationEnv",
    "env_health",
    "load_integration_env",
]
