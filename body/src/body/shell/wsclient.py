"""A WebSocket client (RFC 6455) in the standard library, and why it is here.

WHY NOT `websockets`

  The deployed app uses it: `websockets>=14.0` is a declared dependency of
  the rrrobot 0.2.566 wheel this box holds a copy of
  (`body/env/wheels/rrrobot-0.2.566-py3-none-any.whl`, METADATA), and
  `BrainTransport` defaults `ws_connect` to `websockets.connect`
  (`~/Repos/RRRobot/robot/src/rrrobot/brain_bridge.py`). So it is almost
  certainly importable in `apps_venv`.

  "Almost certainly" is the problem. The wheel goes in with `--no-deps`, this
  session may not touch the Pi, and results 37 B.1 recorded the package COUNT
  in apps_venv (139) but not the list -- so there is no command on this box
  that can be quoted for "websockets is importable there". CLAUDE.md's rule
  is that a check is seen to fail before it is trusted, and this check cannot
  be run at all from here. An ImportError on the robot costs the robot its
  app: `monitor_process` marks ERROR, releases the lock, and nothing restarts
  it (results 37 B.1.5).

  The standard library is the one claim this session can make and keep. What
  the shell needs of RFC 6455 is small -- one text stream, ping/pong, close
  codes -- and all of it is exercised in `tests/body/test_shell_wsclient.py`
  against a real `websockets` server on loopback, which is the same library
  family the brain serves with (`uvicorn` `ws="auto"`, contract 6.5). The
  server side of that test is a TEST dependency of the workspace venv, never
  of the wheel.

WHAT IT DOES NOT DO

  No extensions (no permessage-deflate: it is not negotiated, so the server
  must not use it), no binary application frames (they are read and dropped),
  no continuation across a close. The brain's `/robot` sends JSON text frames
  and nothing else (`brain/body/server.py` uses `websocket.send_json`).
"""

from __future__ import annotations

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
from urllib.parse import urlsplit

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

OP_CONT = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA

#: Refuse a frame bigger than this rather than allocate it. The largest thing
#: the brain sends on this socket is an `assistant_delta`.
MAX_PAYLOAD_BYTES = 8 * 1024 * 1024

#: RFC 6455 7.4.1: 1006 is "abnormal closure", which is never sent on the
#: wire -- it is what a client records when the connection died without one.
CLOSE_ABNORMAL = 1006
CLOSE_NORMAL = 1000


class WebSocketError(Exception):
    """The handshake failed, or the peer broke the framing."""


class WebSocketClosed(Exception):
    """The peer closed. `code` is its close code, or 1006 if there was none."""

    def __init__(self, code: int, reason: str = "") -> None:
        super().__init__(f"closed {code} {reason}".strip())
        self.code = code
        self.reason = reason


class WebSocket:
    """One connection. `recv` blocks; `close` unblocks it from another thread."""

    def __init__(self, sock: socket.socket, url: str) -> None:
        self._sock = sock
        self._reader = sock.makefile("rb")
        self._send_lock = threading.Lock()
        self.url = url
        self.close_code: int | None = None
        self.close_reason: str = ""
        self._closed = False

    # -- reading ------------------------------------------------------------

    def _read_exactly(self, n: int) -> bytes:
        data = self._reader.read(n)
        if data is None or len(data) < n:
            raise WebSocketClosed(self.close_code or CLOSE_ABNORMAL, "eof")
        return data

    def recv(self) -> str:
        """The next text message, reassembled across continuation frames.

        Ping is answered here, so a caller that is only reading still keeps
        the connection alive. Binary frames are dropped; the brain sends none.
        """
        while True:
            is_text, payload = self.recv_message()
            if is_text:
                return payload.decode("utf-8", "replace")

    def recv_message(self) -> tuple[bool, bytes]:
        """The next message and whether it was text. For the VOICE socket.

        `/robot` sends JSON and nothing else, so `recv()` above drops binary
        and returns a string. The gateway's `/v1/realtime` is duplex on ONE
        socket (REWRITE-PLAN 5.2): text frames are control JSON and BINARY
        FRAMES ARE THE TTS PCM (voice protocol v1 section 2.2). The deployed
        app's STT reader has `if isinstance(raw, (bytes, bytearray)): continue
        # STT path is text-only down` (`cortex_client.py:242-243`) -- which is
        correct for a socket that carries no audio down and is the line that
        would silently eat every sample on a socket that does. So the voice
        path gets a reader that says which kind arrived, and `recv()` keeps
        its own contract unchanged for the link that has no binary.
        """
        buffer = bytearray()
        opcode_started: int | None = None
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == OP_CLOSE:
                code, reason = CLOSE_ABNORMAL, ""
                if len(payload) >= 2:
                    code = struct.unpack("!H", payload[:2])[0]
                    reason = payload[2:].decode("utf-8", "replace")
                self.close_code, self.close_reason = code, reason
                try:
                    self._send_frame(OP_CLOSE, payload[:2] or struct.pack("!H", CLOSE_NORMAL))
                except OSError:
                    pass
                raise WebSocketClosed(code, reason)
            if opcode == OP_PING:
                self._send_frame(OP_PONG, payload)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CONT:
                if opcode_started is None:
                    raise WebSocketError("continuation frame with nothing to continue")
            elif opcode in (OP_TEXT, OP_BINARY):
                if opcode_started is not None:
                    raise WebSocketError("new data frame inside a fragmented message")
                opcode_started = opcode
            else:
                raise WebSocketError(f"unknown opcode {opcode:#x}")
            buffer.extend(payload)
            if not fin:
                continue
            started, opcode_started = opcode_started, None
            return started == OP_TEXT, bytes(buffer)

    def _read_frame(self) -> tuple[bool, int, bytes]:
        head = self._read_exactly(2)
        fin = bool(head[0] & 0x80)
        opcode = head[0] & 0x0F
        masked = bool(head[1] & 0x80)
        length = head[1] & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exactly(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exactly(8))[0]
        if length > MAX_PAYLOAD_BYTES:
            raise WebSocketError(f"frame of {length} bytes exceeds the cap")
        mask = self._read_exactly(4) if masked else b""
        payload = self._read_exactly(length) if length else b""
        if masked:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return fin, opcode, payload

    # -- writing ------------------------------------------------------------

    def send_text(self, text: str) -> None:
        self._send_frame(OP_TEXT, text.encode("utf-8"))

    def send_bytes(self, data: bytes) -> None:
        """One binary message. The microphone uplink, and nothing else here.

        `audio.py` is the only caller and reaches it through ONE gate (see
        `MuteGate` there); a second call site anywhere in that module fails
        `tests/body/test_shell_audio.py`'s AST check, because the fault this
        slice exists to stop is a send path that does not consult the mute.
        """
        self._send_frame(OP_BINARY, data)

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        length = len(payload)
        header = bytearray([0x80 | opcode])
        # RFC 6455 5.3: a client MUST mask every frame it sends.
        if length < 126:
            header.append(0x80 | length)
        elif length < (1 << 16):
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        mask = os.urandom(4)
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self._send_lock:
            self._sock.sendall(bytes(header) + masked)

    # -- closing ------------------------------------------------------------

    def close(self, code: int = CLOSE_NORMAL) -> None:
        """Polite close, then a shutdown that unblocks a reader in recv()."""
        if self._closed:
            return
        self._closed = True
        try:
            self._send_frame(OP_CLOSE, struct.pack("!H", code))
        except OSError:
            pass
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._reader.close()
        finally:
            self._sock.close()

    def fileno(self) -> int:
        return self._sock.fileno()


def connect(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
    ssl_context: ssl.SSLContext | None = None,
) -> WebSocket:
    """Open a `ws://` or `wss://` connection and complete the handshake.

    Raises `WebSocketError` if the server answered anything but a valid 101 --
    including the 403 the voice path answers, so the two refusal shapes the
    brain has (403 before accept on voice, 4401 after accept on `/robot`,
    contract 2.4) stay distinguishable by the caller: this raises for the
    first and `recv` raises `WebSocketClosed(4401)` for the second.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("ws", "wss"):
        raise WebSocketError(f"not a websocket url: {url!r}")
    secure = parts.scheme == "wss"
    host = parts.hostname or ""
    port = parts.port or (443 if secure else 80)
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"

    sock = socket.create_connection((host, port), timeout=timeout)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if secure:
            context = ssl_context or ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = [
            f"GET {path} HTTP/1.1",
            f"Host: {host}:{port}" if parts.port else f"Host: {host}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
        ]
        for name, value in (headers or {}).items():
            request.append(f"{name}: {value}")
        sock.sendall(("\r\n".join(request) + "\r\n\r\n").encode("ascii"))

        ws = WebSocket(sock, url)
        status, response_headers = _read_handshake(ws._reader)
        if status != 101:
            raise WebSocketError(f"handshake answered HTTP {status}")
        accept = response_headers.get("sec-websocket-accept", "")
        expected = base64.b64encode(
            hashlib.sha1((key + GUID).encode("ascii")).digest()  # noqa: S324 -- RFC 6455
        ).decode("ascii")
        if accept != expected:
            raise WebSocketError("Sec-WebSocket-Accept did not match the key")
        if response_headers.get("upgrade", "").lower() != "websocket":
            raise WebSocketError("server did not upgrade")
        # Blocking from here: the link's reader thread owns this socket and
        # `close()` from another thread is what unblocks it.
        sock.settimeout(None)
        return ws
    except Exception:
        try:
            sock.close()
        except OSError:
            pass
        raise


def _read_handshake(reader) -> tuple[int, dict[str, str]]:
    status_line = reader.readline()
    if not status_line:
        raise WebSocketError("no response to the handshake")
    parts = status_line.decode("latin-1").strip().split(" ", 2)
    if len(parts) < 2 or not parts[1].isdigit():
        raise WebSocketError(f"bad status line: {status_line!r}")
    status = int(parts[1])
    headers: dict[str, str] = {}
    while True:
        line = reader.readline()
        if not line or line in (b"\r\n", b"\n"):
            break
        name, _, value = line.decode("latin-1").partition(":")
        headers[name.strip().lower()] = value.strip()
    return status, headers
