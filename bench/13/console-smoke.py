"""Build a real Brain (no engines contacted) and check the console mount."""
import asyncio, json, pathlib, sys, tempfile
from brain.app import Brain, Config

async def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    cfg = Config.from_env({
        "BRAIN_STORE_PATH": str(tmp / "hexapod.db"),
        "BRAIN_STORE_SOCKET": "",
        "BRAIN_ALIGN_PREFIX": "0",
        "BRAIN_PREFIX_WARM": "0",
        "BRAIN_VOICE_ENABLED": "0",
        "BRAIN_INTEGRATIONS": "0",
        "BRAIN_VIEWS": "0",
        "BRAIN_PRELUDE": "0",
        "BRAIN_RECALL": "0",
        "BRAIN_PROMPTS_ROOT": "prompts",
        "CONSOLE_TOKEN": "smoke-token",
    })
    brain = Brain(cfg)
    app = await brain.start()
    paths = sorted({getattr(r, "path", None) for r in app.routes if getattr(r, "path", None)})
    print("routes:", json.dumps(paths, indent=1))
    print("console mounted:", brain.console is not None)
    print("engine broadcast:", brain.engine.broadcast.__qualname__)
    doc = app.openapi()
    api_paths = sorted(p for p in doc["paths"] if p.startswith("/api"))
    print("openapi /api paths:", len(api_paths))
    from fastapi.testclient import TestClient
    hdr = {"Authorization": "Bearer smoke-token"}
    with TestClient(app) as c:
        h = c.get("/api/health", headers=hdr)
        print("GET /api/health ->", h.status_code)
        body = h.json()
        print("  units:", [(u["name"], u["state"], (u["health"] or {}).get("status")) for u in body["units"]])
        print("  store schema:", body["store"]["schema_version"], "socket:", body["store"]["socket"])
        print("  perception:", body["perception"]["available"])
        print("  events:", body["events"])
        print("  brain.console:", body["brain"]["console"])
        print("GET /console/ ->", c.get("/console/").status_code)
        print("GET /health ->", c.get("/health").status_code)
        k = c.get("/api/knobs", headers=hdr)
        print("GET /api/knobs ->", k.status_code, k.json()["count"])
        w = c.put("/api/knobs/gate.floor", headers=hdr, json={"value": "enforce"})
        print("PUT knob ->", w.status_code, w.json()["applied"])
        print("  live gate mode:", brain.gates.config.floor_mode)
        led = c.get("/api/ledger?source=console", headers=hdr).json()
        print("  console ledger rows:", led["count"], led["ledger"][0]["json"]["event"])
        print("401:", c.get("/api/health").status_code)
    await brain.stop()

asyncio.run(main())
