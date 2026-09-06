"""`uv run brain`: one asyncio process, the store, the gateway, `/robot`.

Task 08 Goal 1: "`brain/` runs as one asyncio process, `uv run brain`, serving
`/robot` on a configurable port, backed by the store and the model gateway,
with Tier A and Tier B reached over loopback."

What starting the brain does, in order:

1. Read the config: the process environment over an env file (`--env-file`,
   default `.env` beside the repo root), over the defaults below.
2. Open the store. **This process is the store's owner and the only one that
   opens the file for writing** (`docs/contracts/store.md`, Scope). Every
   other process reaches the same four methods over the unix socket started
   in step 3.
3. Start the store socket server, if its directory exists. A missing
   `/run/hexapod` is logged and skipped rather than fatal: perception is a
   later slice and a brain with no socket still serves the robot.
4. Reconcile the boot: non-terminal runs in the store become `error`
   (`docs/rules/brain-core.md` section 1, ops-6).
5. Build the gateway, with the store's `ledger` table as its sink.
6. Align the stable prefix against Tier A's `/tokenize`, once, logging the
   count before and after (task 08 Part D.3). A tier that is down is logged
   and the unaligned prefix is used; the brain still answers.
7. Serve `/robot` and `/health` with uvicorn.

Shutdown reverses it: uvicorn stops, every live run is aborted, the gateway's
pools close, the socket server stops, the store closes.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import logging
import os
import pathlib
import sys
from typing import Any

from . import __version__

log = logging.getLogger("brain.app")

#: `docs/contracts/body-protocol-v1.md` section 1: the Pi's `REACHYD_URL`
#: default is `ws://localhost:18792/robot`, so the contract's port is 18792.
DEFAULT_PORT = 18792
DEFAULT_HOST = "127.0.0.1"
DEFAULT_STORE_PATH = "~/.local/share/hexapod/hexapod.db"
DEFAULT_PROMPTS_ROOT = "prompts"
DEFAULT_TIER_A_URL = "http://127.0.0.1:8000"
DEFAULT_TIER_B_URL = "http://127.0.0.1:8004"


def _flag(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "off", "no", "")


def load_env_file(path: pathlib.Path) -> dict[str, str]:
    """A `KEY=value` file, `#` comments, no interpolation, no shell.

    Deliberately not `python-dotenv`: the file this reads is the same one
    `deploy/brain.service`'s `EnvironmentFile=` reads, and systemd's parser
    has no interpolation either.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


@dataclasses.dataclass
class Config:
    """Every knob this process reads at startup. One env file, one prefix."""

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    store_path: str = DEFAULT_STORE_PATH
    store_socket: str | None = None
    prompts_root: str = DEFAULT_PROMPTS_ROOT
    tier_a_url: str = DEFAULT_TIER_A_URL
    tier_b_url: str = DEFAULT_TIER_B_URL
    tier_a_model: str = "tier-a"
    tier_b_model: str = "tier-b"
    session_id: str = "reachy"
    token: str | None = None
    align: bool = True
    debug_frames: bool = False
    max_tokens: int = 512
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Config:
        env = dict(env if env is not None else os.environ)
        get = env.get
        from .store import DEFAULT_SOCKET_PATH

        return cls(
            host=get("BRAIN_HOST", DEFAULT_HOST),
            port=int(get("BRAIN_PORT", str(DEFAULT_PORT))),
            store_path=get("BRAIN_STORE_PATH", DEFAULT_STORE_PATH),
            store_socket=get("BRAIN_STORE_SOCKET", DEFAULT_SOCKET_PATH),
            prompts_root=get("BRAIN_PROMPTS_ROOT", DEFAULT_PROMPTS_ROOT),
            tier_a_url=get("BRAIN_TIER_A_URL", DEFAULT_TIER_A_URL),
            tier_b_url=get("BRAIN_TIER_B_URL", DEFAULT_TIER_B_URL),
            tier_a_model=get("BRAIN_TIER_A_MODEL", "tier-a"),
            tier_b_model=get("BRAIN_TIER_B_MODEL", "tier-b"),
            session_id=get("BRAIN_SESSION_ID", "reachy"),
            token=get("BRAIN_TOKEN") or None,
            align=_flag(get("BRAIN_ALIGN_PREFIX"), True),
            debug_frames=_flag(get("BRAIN_DEBUG_FRAMES"), False),
            max_tokens=int(get("BRAIN_MAX_TOKENS", "512")),
            log_level=get("BRAIN_LOG_LEVEL", "INFO"),
        )


class Brain:
    """The process: everything built, wired and torn down in one place."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.store: Any = None
        self.store_server: Any = None
        self.gateway: Any = None
        self.assembler: Any = None
        self.engine: Any = None
        self.hub: Any = None
        self.app: Any = None
        self.aligned: Any = None
        self._stopped = False

    async def start(self) -> Any:
        from .body import ConvergeState, Hub, build_app
        from .context import ContextAssembler, tier_a_counter
        from .gateway import GatewayConfig, ModelGateway, TierConfig, store_ledger_sink
        from .store import Store, StoreServer
        from .turn import RunEngine

        cfg = self.config
        self.store = Store.open(pathlib.Path(cfg.store_path).expanduser())
        log.info(
            "store: %s (schema version %s)", self.store.path, self.store.schema_version
        )
        if self.store.current_session_id() is None:
            # First boot: open the day so `state.session_id` exists and the
            # 04:00 boundary has a previous session to name.
            self.store.day_boundary(writer="brain.app", session_id=cfg.session_id)

        self.store_server = await self._start_store_socket(StoreServer)

        self.gateway = ModelGateway(
            GatewayConfig(
                a=TierConfig(base_url=cfg.tier_a_url, served_model_name=cfg.tier_a_model),
                b=TierConfig(base_url=cfg.tier_b_url, served_model_name=cfg.tier_b_model),
            ),
            ledger=store_ledger_sink(self.store),
        )

        self.assembler = ContextAssembler(pathlib.Path(cfg.prompts_root).expanduser())
        self._align(tier_a_counter)

        self.hub = Hub()
        self.engine = RunEngine(
            store=self.store,
            gateway=self.gateway,
            assembler=self.assembler,
            broadcast=self.hub.broadcast,
            max_tokens=cfg.max_tokens,
        )
        self.hub.on_robot_overflow = self.engine.on_robot_overflow
        closed = self.engine.reconcile_boot()
        log.info("boot reconcile: %d non-terminal run(s) closed as error", len(closed))

        self.app = build_app(
            engine=self.engine,
            hub=self.hub,
            converge=ConvergeState(self.store),
            token=cfg.token,
            debug_frames=cfg.debug_frames,
            default_session_id=cfg.session_id,
            health=self.health,
            lifespan=self._lifespan,
        )
        return self.app

    @contextlib.asynccontextmanager
    async def _lifespan(self, app: Any):
        """Teardown runs inside uvicorn's shutdown, not after `serve()`.

        uvicorn's `capture_signals` re-raises the signal it caught once
        `serve()` returns, so a `finally` after `serve()` is not reached on a
        SIGTERM -- which is exactly how `systemctl stop` ends this process.
        Hanging the teardown on the ASGI lifespan puts it inside "Waiting for
        application shutdown", where it is reached every time.
        """
        yield
        await self.stop()

    async def _start_store_socket(self, store_server_cls: Any) -> Any:
        path = self.config.store_socket
        if not path:
            return None
        parent = pathlib.Path(path).expanduser().parent
        if not parent.is_dir():
            log.warning(
                "store socket directory %s does not exist; the socket is not "
                "started (perception is a later slice)",
                parent,
            )
            return None
        server = store_server_cls(self.store, path)
        try:
            await server.start()
        except OSError as exc:
            log.warning("store socket %s could not be started: %s", path, exc)
            return None
        log.info("store socket: %s", server.path)
        return server

    def _align(self, tier_a_counter: Any) -> None:
        """Task 08 Part D.3: pad once at startup and log before and after."""
        before = self.assembler.count_tokens(self.assembler.base_prefix)
        if not self.config.align:
            log.info("context: prefix alignment disabled; %d tokens (approx)", before)
            return
        log.info("context: aligning the stable prefix (%d tokens by word budget)", before)
        try:
            counter = tier_a_counter(self.config.tier_a_url, self.config.tier_a_model)
            self.aligned = self.assembler.align(counter)
        except Exception as exc:  # noqa: BLE001 - a tier that is down must not stop the brain
            log.warning(
                "context: Tier A /tokenize is unreachable (%s); serving the "
                "unaligned prefix",
                exc,
            )
            return
        log.info(
            "context: prefix aligned %d -> %d tokens (+%d padding, %d block(s))",
            self.aligned.tokens_before,
            self.aligned.tokens_after,
            self.aligned.padding_tokens,
            self.aligned.tokens_after // 1600,
        )

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "session_id": self.store.current_session_id() if self.store else None,
            "store": str(self.store.path) if self.store else None,
            "schema_version": self.store.schema_version if self.store else None,
            "prefix_tokens": self.aligned.tokens_after if self.aligned else None,
            "store_socket": str(self.store_server.path) if self.store_server else None,
        }

    async def stop(self) -> None:
        """Abort every run, close the pools, the socket and the store. Idempotent."""
        if self._stopped:
            return
        self._stopped = True
        if self.engine is not None:
            with contextlib.suppress(Exception):
                await self.engine.aclose()
        if self.gateway is not None:
            with contextlib.suppress(Exception):
                await self.gateway.aclose()
        if self.store_server is not None:
            with contextlib.suppress(Exception):
                await self.store_server.stop()
        if self.store is not None:
            self.store.close()
        log.info("brain stopped")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="brain",
        description=(
            "The Hexapod brain: one asyncio process serving body protocol v1 "
            "on /robot, backed by the store and the model gateway."
        ),
        epilog=(
            "Configuration comes from the process environment, then --env-file "
            "(default .env), then the built-in defaults. Every setting has a "
            "BRAIN_* name; see deploy/brain.env.example."
        ),
    )
    parser.add_argument("--host", default=None, help=f"bind address (default {DEFAULT_HOST})")
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"/robot port (default {DEFAULT_PORT}, the body contract's)",
    )
    parser.add_argument("--store", default=None, help=f"store path (default {DEFAULT_STORE_PATH})")
    parser.add_argument("--store-socket", default=None, help="unix socket for other processes")
    parser.add_argument("--prompts", default=None, help="prompts/ root for context assembly")
    parser.add_argument("--tier-a-url", default=None, help=f"default {DEFAULT_TIER_A_URL}")
    parser.add_argument("--tier-b-url", default=None, help=f"default {DEFAULT_TIER_B_URL}")
    parser.add_argument("--session", default=None, help="default session id (contract: reachy)")
    parser.add_argument(
        "--env-file", default=".env", help="KEY=value file read under the environment"
    )
    parser.add_argument(
        "--no-align",
        action="store_true",
        help="skip the startup prefix alignment against Tier A's /tokenize",
    )
    parser.add_argument(
        "--debug-frames",
        action="store_true",
        help="validate every frame against body-protocol-v1.schema.json",
    )
    parser.add_argument("--log-level", default=None, help="default INFO")
    parser.add_argument("--version", action="version", version=f"brain {__version__}")
    return parser.parse_args(argv)


def config_from(args: argparse.Namespace) -> Config:
    """The env file under the process environment, then the flags on top."""
    env = load_env_file(pathlib.Path(args.env_file).expanduser())
    env.update(os.environ)
    config = Config.from_env(env)
    for flag, field in (
        ("host", "host"),
        ("port", "port"),
        ("store", "store_path"),
        ("store_socket", "store_socket"),
        ("prompts", "prompts_root"),
        ("tier_a_url", "tier_a_url"),
        ("tier_b_url", "tier_b_url"),
        ("session", "session_id"),
        ("log_level", "log_level"),
    ):
        value = getattr(args, flag, None)
        if value is not None:
            setattr(config, field, value)
    if args.no_align:
        config.align = False
    if args.debug_frames:
        config.debug_frames = True
    return config


async def serve(config: Config) -> None:
    """Build everything, run uvicorn, tear everything down."""
    import uvicorn

    brain = Brain(config)
    app = await brain.start()
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=config.host,
            port=config.port,
            log_level=config.log_level.lower(),
            access_log=False,
            # "auto" rather than "websockets": uvicorn 0.52 deprecates the
            # named implementation and will repoint it at websockets-sansio.
            ws="auto",
        )
    )
    log.info("brain: serving /robot on ws://%s:%d/robot", config.host, config.port)
    try:
        await server.serve()
    finally:
        await brain.stop()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = config_from(args)
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    try:
        asyncio.run(serve(config))
    except KeyboardInterrupt:
        log.info("brain: interrupted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
