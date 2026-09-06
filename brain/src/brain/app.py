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
7. Mount the voice gateway's `/v1/realtime` on the same app (task 09 Part C;
   `REWRITE-PLAN.md` 6.2, "the gateway is a module inside the brain
   process"). No engine is contacted here: the STT socket is opened per
   client and the TTS client on the first clause, so a brain with neither
   engine up still serves `/robot`.
8. Serve `/robot`, `/v1/realtime` and `/health` with uvicorn, on one
   listener of one app per (host, port): the brain's port (18792) and the
   voice port (18800, the Pi's `CORTEX_WS_URL` default), each on every
   address `BRAIN_HOST` names (it takes a comma-separated list, so the
   deployed brain answers the robot on the LAN and its own unit's health
   barriers on 127.0.0.1 without binding 0.0.0.0).

9. Warm the prefix: one synthetic turn on the aligned prefix, spawned on the
   ASGI lifespan's startup so it runs with the listener already up. `/health`
   answers 200 with `status: "warming"` until it finishes and `"ok"` after
   (task 10 Part A.3; `BRAIN_PREFIX_WARM=0` skips it). Task 09 finding 11:
   the first turn after a restart paid 6.6 s for a cold prefix, and it was a
   person's.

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
import re
import sys
import time
from typing import Any

from . import __version__
from .gateway_voice import VoiceConfig
from .turn.pacing import PROGRESS, PacingConfig

log = logging.getLogger("brain.app")

#: `docs/contracts/body-protocol-v1.md` section 1: the Pi's `REACHYD_URL`
#: default is `ws://localhost:18792/robot`, so the contract's port is 18792.
DEFAULT_PORT = 18792
DEFAULT_HOST = "127.0.0.1"
DEFAULT_STORE_PATH = "~/.local/share/hexapod/hexapod.db"
DEFAULT_PROMPTS_ROOT = "prompts"
DEFAULT_TIER_A_URL = "http://127.0.0.1:8000"
DEFAULT_TIER_B_URL = "http://127.0.0.1:8004"

#: Task 10 Part A.3, the warm turn's user text. Short, harmless, and never
#: persisted: it goes straight to the gateway, so it reaches no session, no
#: `turns` row and no robot. Task 09 finding 11: a cold prefix cost 6.6 s on
#: the first turn after a brain restart (`cached 0` against `cached 14112` on
#: every turn after it), and that turn was a person's.
WARM_TEXT = "Say ok."

#: The warm turn's own deadline. Generous: on a cold prefix task 09 measured
#: 6.6 s for the first turn, and a warm-up that gave up before the prefix was
#: cached would have cost the start time without buying the cache.
WARM_DEADLINE_S = 120.0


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
    #: Task 10 Part A.3: one synthetic turn on the aligned prefix before
    #: `/health` reports ready. `BRAIN_PREFIX_WARM=0` turns it off.
    prefix_warm: bool = True
    prefix_warm_max_tokens: int = 8
    debug_frames: bool = False
    max_tokens: int = 512
    log_level: str = "INFO"
    #: Task 10 Part D: `turn.decode_pacing` and its three sizes, all
    #: `BRAIN_PACING_*` except the mode itself (`BRAIN_DECODE_PACING`).
    #: Default `off`, which is the continuous path.
    pacing: Any = None
    #: Task 09 Part C: the voice gateway's own keys, all `BRAIN_VOICE_*`.
    voice: Any = None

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
            prefix_warm=_flag(get("BRAIN_PREFIX_WARM"), True),
            prefix_warm_max_tokens=int(get("BRAIN_PREFIX_WARM_MAX_TOKENS", "8")),
            debug_frames=_flag(get("BRAIN_DEBUG_FRAMES"), False),
            max_tokens=int(get("BRAIN_MAX_TOKENS", "512")),
            log_level=get("BRAIN_LOG_LEVEL", "INFO"),
            pacing=PacingConfig.from_env(env),
            voice=VoiceConfig.from_env(env),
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
        self.stt: Any = None
        self.tts: Any = None
        self.aligned: Any = None
        #: Task 10 Part A.3: `/health` reports `warming` until the synthetic
        #: turn on the aligned prefix has finished (or failed).
        self.ready = not config.prefix_warm
        self.warm: dict[str, Any] | None = None
        self._warm_task: Any = None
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
        pacing: PacingConfig = cfg.pacing or PacingConfig()
        self.engine = RunEngine(
            store=self.store,
            gateway=self.gateway,
            assembler=self.assembler,
            broadcast=self.hub.broadcast,
            max_tokens=cfg.max_tokens,
            # Task 10 Part D. `PROGRESS` is the process-wide registry the
            # voice session attaches its unspoken-buffer hook to; a session
            # with nothing attached reads as None and the paced mode degrades
            # to continuous for that turn (`turn/pacing.py`).
            pacing=pacing,
            speech_progress=PROGRESS.get,
        )
        if pacing.paced:  # `paced` or `paced_first_clause`
            log.info(
                "turn: decode_pacing=%s (burst %d tokens, buffer %.1f s at %.0f chars/s)",
                pacing.mode,
                pacing.burst_tokens,
                pacing.buffer_s,
                pacing.chars_per_s,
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
        self._mount_voice()
        return self.app

    def _mount_voice(self) -> None:
        """Task 09 Part C.5: `/v1/realtime` on the same app and the same port.

        Nothing is contacted here. `NemoSpeechWsEngine` dials
        `stt-nemo-speech.service` when a client connects -- the brain opens no
        CUDA context of its own (task 09 Part B) -- and `Qwen3TtsEngine` opens
        its HTTP client on the first clause, so a brain with neither engine up
        still serves `/robot` and answers `/health`.
        """
        voice: VoiceConfig = self.config.voice or VoiceConfig()
        if not voice.enabled:
            log.info("voice: gateway disabled (BRAIN_VOICE_ENABLED=0)")
            return
        from .gateway_voice import NemoSpeechWsEngine, Qwen3TtsEngine, mount_voice

        voice.debug_frames = voice.debug_frames or self.config.debug_frames
        self.stt = NemoSpeechWsEngine(
            url=voice.stt_url,
            language=voice.stt_language,
            punctuation=voice.stt_punctuation,
            connect_timeout=voice.stt_connect_timeout,
        )
        self.tts = Qwen3TtsEngine(
            url=voice.tts_url,
            voice=voice.tts_voice,
            model=voice.tts_model,
            sample_rate=voice.tts_sample_rate,
        )
        mount_voice(
            self.app,
            config=voice,
            stt_engine=self.stt,
            tts_engine=self.tts,
            engine=self.engine,
            hub=self.hub,
            default_session_id=self.config.session_id,
        )
        log.info(
            "voice: serving %s (drive_turns=%s, stt=%s, token=%s)",
            voice.path,
            voice.drive_turns,
            voice.stt_url,
            "set" if voice.token else "open",
        )

    @contextlib.asynccontextmanager
    async def _lifespan(self, app: Any):
        """Startup warms the prefix; teardown runs inside uvicorn's shutdown.

        uvicorn's `capture_signals` re-raises the signal it caught once
        `serve()` returns, so a `finally` after `serve()` is not reached on a
        SIGTERM -- which is exactly how `systemctl stop` ends this process.
        Hanging the teardown on the ASGI lifespan puts it inside "Waiting for
        application shutdown", where it is reached every time.

        The warm turn (task 10 Part A.3) is spawned here rather than awaited
        in `start()`, so the listener is already up while it runs: `/health`
        answers 200 with `status: warming` throughout, which is what makes the
        state observable to anything waiting on readiness instead of on a
        socket.
        """
        if self.config.prefix_warm:
            self._warm_task = asyncio.create_task(self.warm_prefix(), name="prefix-warm")
        yield
        if self._warm_task is not None and not self._warm_task.done():
            self._warm_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._warm_task
        await self.stop()

    async def warm_prefix(self) -> dict[str, Any]:
        """One synthetic turn on the aligned prefix, then `/health` is ready.

        Task 10 Part A.3, from task 09 finding 11: the first turn after a
        brain restart paid 6.6 s for a cold prefix, and it was a spoken one.
        This turn is the same shape as a real one -- the assembler's own
        `messages`, so the aligned prefix is the text Tier A caches -- with a
        tiny `max_tokens`, priority 0 and thinking off. It goes straight to
        the gateway: no run, no session, no `turns` row, no frame to the
        robot. The gateway's ledger row (tagged `consumer=warm`) is the only
        trace, and that is the record.

        A tier that is down must not leave the brain unready forever: the
        failure is logged, `ready` is set anyway, and the next real turn pays
        what task 09 measured.
        """
        from .gateway import TurnRequest, UsageDelta

        t0 = time.monotonic()
        result: dict[str, Any] = {
            "ran": True, "ok": False, "max_tokens": self.config.prefix_warm_max_tokens
        }
        try:
            built = self.assembler.build(WARM_TEXT)
            req = TurnRequest(
                tier="a",
                priority=0,
                deadline_s=WARM_DEADLINE_S,
                thinking=False,
                messages=built.messages,
                max_tokens=self.config.prefix_warm_max_tokens,
                tags={"consumer": "warm"},
            )
            async for delta in self.gateway.stream_turn(req):
                if isinstance(delta, UsageDelta):
                    result["prompt_tokens"] = delta.prompt_tokens
                    result["cached_tokens"] = delta.cached_tokens
                    result["completion_tokens"] = delta.completion_tokens
            result["ok"] = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a tier that is down must not block readiness
            result["error"] = f"{type(exc).__name__}: {exc}"
            log.warning("context: prefix warm failed (%s); serving anyway", exc)
        finally:
            result["ms"] = int((time.monotonic() - t0) * 1000)
            self.warm = result
            self.ready = True
        if result["ok"]:
            log.info(
                "context: prefix warm %d ms (prompt %s, cached %s, %s completion token(s))",
                result["ms"],
                result.get("prompt_tokens"),
                result.get("cached_tokens"),
                result.get("completion_tokens"),
            )
        return result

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
        """200 either way; `status` is `warming` until the warm turn is done.

        Task 10 Part A.3. The HTTP status never changes, because both
        `ExecStartPre` barriers in `deploy/brain.service` and every other
        waiter on this box are a bare `curl -sf .../health`: a 503 here would
        turn a warm-up into a start failure. Readiness is a field.
        """
        return {
            "status": "ok" if self.ready else "warming",
            "prefix_warm": self.warm,
            "version": __version__,
            "session_id": self.store.current_session_id() if self.store else None,
            "store": str(self.store.path) if self.store else None,
            "schema_version": self.store.schema_version if self.store else None,
            "prefix_tokens": self.aligned.tokens_after if self.aligned else None,
            "store_socket": str(self.store_server.path) if self.store_server else None,
            "voice": {
                "path": self.config.voice.path if self.config.voice else None,
                "enabled": bool(self.config.voice and self.config.voice.enabled),
                "drive_turns": bool(self.config.voice and self.config.voice.drive_turns),
                "port": self.config.voice.port if self.config.voice else None,
                "stt_url": self.config.voice.stt_url if self.config.voice else None,
            },
        }

    async def stop(self) -> None:
        """Abort every run, close the pools, the socket and the store. Idempotent."""
        if self._stopped:
            return
        self._stopped = True
        if self.engine is not None:
            with contextlib.suppress(Exception):
                await self.engine.aclose()
        for engine in (self.tts, self.stt):
            if engine is not None:
                with contextlib.suppress(Exception):
                    await engine.aclose()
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
    parser.add_argument(
        "--host",
        default=None,
        help=(
            f"bind address, or several separated by commas -- one listening "
            f"socket each (default {DEFAULT_HOST})"
        ),
    )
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
    """Build everything, run uvicorn, tear everything down.

    One app, one process, and one listening socket per (host, port) pair: the
    brain's port (the body contract's 18792) and the voice gateway's (the
    voice contract's 18800, which is the Pi's `CORTEX_WS_URL` default), each
    on every address `BRAIN_HOST` names. uvicorn takes them all as pre-bound
    sockets, so there is one server, one event loop and one run engine behind
    every one of them, and every route answers on all of them.

    `BRAIN_HOST` is a **comma-separated list** (task 09, before Part D). The
    robot reaches this box on the LAN address and everything else on it --
    both `ExecStartPre` health barriers in `deploy/brain.service`,
    `deploy/check-models.sh`, and Part E's tooling -- uses `127.0.0.1`, so
    the deployed value is `127.0.0.1,10.0.0.44,10.0.0.42`: three explicit
    addresses rather than `0.0.0.0`, which would also have published the brain
    on `docker0` (172.17.0.1) and on every interface added later. Both LAN
    addresses stay bound so that pointing the robot at either one is a
    `body/env/overrides.env` change and not a brain change; task 09 Part D
    added 10.0.0.42 and task 10 Part B counted the six resulting listeners.
    """
    import uvicorn

    brain = Brain(config)
    app = await brain.start()
    hosts = _hosts(config.host)
    uconfig = uvicorn.Config(
        app,
        host=hosts[0],
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=False,
        # "auto" rather than "websockets": uvicorn 0.52 deprecates the
        # named implementation and will repoint it at websockets-sansio.
        ws="auto",
    )
    server = uvicorn.Server(uconfig)
    voice = config.voice
    second = voice.port if voice and voice.enabled else 0
    pairs = [(host, config.port) for host in hosts]
    if second and second != config.port:
        # `BRAIN_VOICE_HOST` overrides the list for the voice listener only;
        # empty (the default) means the same addresses as `/robot`.
        voice_hosts = _hosts(voice.host) if voice and voice.host else hosts
        pairs += [(host, second) for host in voice_hosts]
    sockets = [_bind(uvicorn, uconfig, host, port) for host, port in pairs]
    # Every `uvicorn.Config` above re-ran uvicorn's `dictConfig`, so
    # `uvicorn.error` -- which is the logger that prints the WebSocket request
    # line, query string and all -- has new handlers. Re-install the mask over
    # them before a single handshake is served (`bench/09/partD/03-verify.txt`,
    # FINDING 1).
    install_token_masking()
    log.info(
        "brain: serving /robot%s on %s",
        " and " + voice.path if voice and voice.enabled else "",
        ", ".join(f"ws://{host}:{port}" for host, port in pairs),
    )
    try:
        await server.serve(sockets=sockets)
    finally:
        await brain.stop()


def _hosts(spec: str | None) -> list[str]:
    """`BRAIN_HOST` as a list of bind addresses, `,`-separated.

    One address is the ordinary case and reads exactly as it did before.
    Several is what the robot needs: the LAN address for the Pi and
    `127.0.0.1` for the unit's own health barriers, without `0.0.0.0`
    publishing the brain on `docker0` as well.
    """
    found = [host.strip() for host in (spec or "").split(",") if host.strip()]
    return found or [DEFAULT_HOST]


def _bind(uvicorn: Any, uconfig: Any, host: str, port: int) -> Any:
    """One listening socket for the same app, bound uvicorn's own way."""
    other = uvicorn.Config(
        uconfig.app,
        host=host,
        port=port,
        log_level=uconfig.log_level,
        access_log=False,
        ws="auto",
    )
    return other.bind_socket()


#: The voice token as it rides in a query string: `token=<value>` up to the
#: first delimiter. The character class is the one in the `sed` recorded in
#: `bench/09/partD/03-verify.txt`, so the live log and the historical one are
#: scrubbed by the same rule.
_TOKEN_IN_TEXT = re.compile(r"(\btoken=)[^\s&\"'<>]+", re.IGNORECASE)
#: The other carrier of the same secret: voice contract 1, "Auth carrier".
_BEARER_IN_TEXT = re.compile(r"(\bBearer\s+)[^\s\"'<>]+", re.IGNORECASE)
#: `"...?token=%s"`, `"Bearer %s"`: the value is in the args, with no
#: `token=` of its own, and the placeholder sits where the value would be --
#: so such a record is formatted first and masked after.
_SECRET_BEFORE_PLACEHOLDER = re.compile(r"(\btoken=|\bBearer\s+)\s*%", re.IGNORECASE)

MASKED = "<masked>"

#: Every logger seen to carry a token. `uvicorn.error` is not a typo and is
#: the one that matters: uvicorn logs the WebSocket request line through the
#: *error* logger, not the access logger (`uvicorn/protocols/websockets/
#: websockets_impl.py:281`), which is why `access_log=False` in `serve()`
#: never suppressed it.
MASKED_LOGGERS = ("uvicorn.access", "uvicorn.error", "uvicorn", "websockets")


def mask_secrets(text: str) -> str:
    """`token=<value>` -> `token=<masked>`; the same for `Bearer <value>`."""
    text = _TOKEN_IN_TEXT.sub(r"\1" + MASKED, text)
    return _BEARER_IN_TEXT.sub(r"\1" + MASKED, text)


class TokenMaskingFilter(logging.Filter):
    """Mask the voice token wherever a log record carries it.

    `bench/09/partD/03-verify.txt` FINDING 1: every WebSocket handshake wrote
    the robot's `CORTEX_AUTH_TOKEN` into `~/.local/state/hexapod/log/brain.log`
    in clear text, because uvicorn prints the request line verbatim and the
    voice contract's second auth carrier is `?token=<token>`
    (`docs/contracts/voice-protocol-v1.md` section 1). The gateway prefers the
    `Authorization: Bearer` header, but the Pi sends both carriers always, so
    the query form cannot be dropped and the log has to be filtered instead.

    Both halves of a record are masked, because either can carry the value:
    the message when it is preformatted, and the args when the message is a
    `%s` template -- which is exactly how uvicorn logs the path. Masking is
    done on the record itself, so it holds for every handler and for anything
    that reads `record.msg` later.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # A `token=%s` template hides the value in an arg that carries no
        # `token=` of its own, and masking the template would eat the
        # placeholder itself. Such a record is formatted first -- into the
        # same text a handler would have produced -- and masked below as an
        # ordinary message with no args left.
        if (
            record.args
            and isinstance(record.msg, str)
            and _SECRET_BEFORE_PLACEHOLDER.search(record.msg)
        ):
            with contextlib.suppress(Exception):
                record.msg = record.getMessage()
                record.args = ()
        if isinstance(record.msg, str):
            record.msg = mask_secrets(record.msg)
        args = record.args
        if isinstance(args, tuple):
            record.args = tuple(
                mask_secrets(arg) if isinstance(arg, str) else arg for arg in args
            )
        elif isinstance(args, dict):
            record.args = {
                key: mask_secrets(value) if isinstance(value, str) else value
                for key, value in args.items()
            }
        return True


def install_token_masking(names: tuple[str, ...] = MASKED_LOGGERS) -> TokenMaskingFilter:
    """Attach one `TokenMaskingFilter` to the loggers that can leak, and root.

    A filter on a *logger* only sees records logged through that logger:
    records that arrive by propagation are filtered by the ancestors'
    *handlers*, never by the ancestor loggers. Each name therefore gets the
    filter on both sides -- on the logger, and on whatever handlers it owns --
    and so does the root, whose `basicConfig` handler is what a propagated
    record reaches.

    Call it again after building a `uvicorn.Config`: its constructor applies
    uvicorn's own `dictConfig`, which gives `uvicorn.error` a fresh handler
    and sets `propagate = False` (`uvicorn/config.py:297, 82-140`). Filters on
    a logger survive `dictConfig` -- it replaces handlers, not filters -- but
    the new handlers have none, and the root no longer sees those records at
    all. Idempotent, and it returns the one filter instance in use.
    """
    loggers = [logging.getLogger(name) for name in names] + [logging.getLogger()]
    targets: list[Any] = list(loggers)
    for logger in loggers:
        targets += logger.handlers
    existing = [flt for t in targets for flt in t.filters if isinstance(flt, TokenMaskingFilter)]
    masker = existing[0] if existing else TokenMaskingFilter()
    for target in targets:
        if not any(isinstance(flt, TokenMaskingFilter) for flt in target.filters):
            target.addFilter(masker)
    return masker


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = config_from(args)
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    install_token_masking()
    try:
        asyncio.run(serve(config))
    except KeyboardInterrupt:
        log.info("brain: interrupted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
