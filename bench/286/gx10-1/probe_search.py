#!/usr/bin/env python
"""286 step 1: one observed Roon search page, read from the core's own answer.

**WHY A SEPARATE EXTENSION AND NOT THE BRAIN'S TOKEN.** Two sockets under one
`extension_id` against one core is a race with the live robot, and the robot's
music link is not a bench. So this probe registers its OWN extension
(`ca.ctrlaltdelight.hexapod-probe`, shown in Roon as "Hexapod probe") with no
token and waits for Ryan to click Enable. The token the core then mints is held
in memory for the life of the process, never written and never printed.

**WHAT IS NEVER PRINTED.** The core's address and the minted token. The address
is read by the brain's own non-executing parser
(`brain.integrations.secrets.load_integration_env`, which calls
`brain.app.load_env_file`) and is REDACTED out of every line this script emits,
including exception text -- `base.sanitize_error` strips query strings and
bearer shapes but a bare `host:port` from an `OSError` survives it, so the host
is matched and replaced here as well.

**THE FOUR CALLS** (brief 286 step 1), each recorded with its `action`,
`list.title`, `list.count` and every item's `title`, `subtitle`, `hint` and
`input_prompt`. No `item_key` is written, because a key is scoped to the
session that issued it and is of no use in a record.

  1. `browse` hierarchy `search`, `pop_all`, no input: the root of the search
     hierarchy, and whether its item carries `input_prompt`.
  2. `browse` hierarchy `search`, `input: <query>`: the category page. The
     heading titles ARE the measurement.
  3. the same with `search_input: <query>` and no `input`: the control. If the
     brief's reading is right this reproduces the live failure.
  4. the artists heading from (2), entered, and its first page loaded.

Calls 2 and 3 are the treatment and its control over one query, in one
session, against one core, interleaved by nothing else: the only difference
between them is the field name.

Run from the live venv:
    UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv UV_NO_SYNC=1 \
    PYTHONPATH=<wt>/brain/src:... .venv/bin/python bench/286/gx10-1/probe_search.py \
        --out <dir> [--wait-seconds 600] [--query Ninajirachi]

Nothing is played: there is no transport call anywhere in this file.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from typing import Any

#: Our own identity, distinct from the robot's `ca.ctrlaltdelight.hexapod`.
PROBE_EXTENSION = {
    "extension_id": "ca.ctrlaltdelight.hexapod-probe",
    "display_name": "Hexapod probe",
    "display_version": "1.0.0",
    "publisher": "ctrlaltdelight",
    "email": "ryan@ctrlaltdelight.ca",
}

#: `roonapi` 0.1.6 `_request` polls 50 x 0.05 s; a page is browse + load, so a
#: silent core costs ~5.0 s per page (results 256's shape). Noted per call.
POLL_BUDGET_S = 2.5

FIELDS = ("title", "subtitle", "hint", "input_prompt")


class Redactor:
    """Replace the core's address with a placeholder in every string emitted."""

    def __init__(self, *secrets: str) -> None:
        self._secrets = tuple(s for s in secrets if s and len(s) > 2)

    def __call__(self, text: object) -> str:
        out = " ".join(str(text).split())
        for secret in self._secrets:
            out = out.replace(secret, "<core>")
        return out


def page_record(browsed: Any, loaded: Any, *, red: Redactor) -> dict[str, Any]:
    """`list.title`/`list.count` and the items' four fields. Titles only."""
    rec: dict[str, Any] = {}
    if isinstance(browsed, dict):
        rec["browse_action"] = red(browsed.get("action") or "")
        blist = browsed.get("list")
        if isinstance(blist, dict):
            rec["browse_list_title"] = red(blist.get("title") or "")
            rec["browse_list_count"] = blist.get("count")
            rec["browse_list_level"] = blist.get("level")
            rec["browse_list_hint"] = red(blist.get("hint") or "")
    else:
        rec["browse_answered"] = False
    if isinstance(loaded, dict):
        llist = loaded.get("list")
        if isinstance(llist, dict):
            rec["load_list_title"] = red(llist.get("title") or "")
            rec["load_list_count"] = llist.get("count")
        items = loaded.get("items") or []
        rec["load_items_returned"] = len(items)
        rec["items"] = [
            {f: (red(i.get(f)) if i.get(f) is not None else None) for f in FIELDS}
            for i in items
            if isinstance(i, dict)
        ]
    else:
        rec["load_answered"] = False
    return rec


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, help="output directory (created)")
    ap.add_argument("--query", default="Ninajirachi")
    ap.add_argument("--wait-seconds", type=float, default=600.0,
                    help="how long to wait for Ryan to click Enable")
    ap.add_argument("--use-brain-token", action="store_true",
                    help="FALLBACK ONLY (brief 286 step 1): register as the BRAIN's "
                         "extension with the brain's own token, read from the path "
                         "`ROON_TOKEN_FILE` names by the same non-executing parser. "
                         "Legitimate only inside an announced brain outage: one "
                         "socket per extension id against one core. No path and no "
                         "token on the command line.")
    args = ap.parse_args(argv)

    out = pathlib.Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    import brain
    here = str(pathlib.Path(__file__).resolve().parents[3])
    assert brain.__file__.startswith(here + "/"), (
        f"brain is imported from {brain.__file__}, not from {here}")

    from brain.integrations.roon import (
        BROWSE_PAGE,
        EXTENSION_INFO,
        MUSIC_ZONE_KEY,
        SEARCH_CATEGORY,
        SEARCH_HIERARCHY,
        ZONE_DEFAULT,
        install_keepalive_fix,
        read_token,
        resolve_zone,
        split_core,
        token_path,
    )
    from brain.integrations.secrets import load_integration_env

    env = load_integration_env()
    core = env.get("ROON_CORE")
    if not core:
        print("FAILED: ROON_CORE is absent from the integrations env", flush=True)
        return 2
    host, port = split_core(core)
    red = Redactor(core, host, f"{host}:{port}", f"ws://{host}:{port}/api")
    print(f"core: set (address redacted); port_is_default={port == 9330}", flush=True)

    #: **A TOKEN IS BOUND TO THE `extension_id` THAT MINTED IT**, so the
    #: fallback cannot wear the probe's identity: it registers as the BRAIN's
    #: extension with the brain's token, which is the whole reason the brief
    #: puts that path inside a brain outage. One socket per id against one
    #: core; two is a race with the live robot.
    token = None
    token_source = "pairing (no token)"
    appinfo = PROBE_EXTENSION
    if args.use_brain_token:
        token = read_token(token_path(env))
        if not token:
            print("FAILED: ROON_TOKEN_FILE names no readable token", flush=True)
            return 2
        token_source = "brain token file (fallback, inside a brain outage)"
        appinfo = EXTENSION_INFO
    print(f"token source: {token_source}; "
          f"identity: {appinfo['extension_id']}", flush=True)

    from roonapi import RoonApi

    install_keepalive_fix()
    started = time.monotonic()
    try:
        api = RoonApi(appinfo, token, host, port, blocking_init=False)
    except Exception as exc:  # noqa: BLE001
        print(f"FAILED: RoonApi construction: {type(exc).__name__}: {red(exc)}",
              flush=True)
        return 2

    result: dict[str, Any] = {
        "task": "286 step 1",
        "box": "gx10-1",
        "agent": "gx10-1 worker session (claude opus 5), task 286",
        "extension_id": appinfo["extension_id"],
        "display_name": appinfo["display_name"],
        "token_source": token_source,
        "query": args.query,
        "poll_budget_s": POLL_BUDGET_S,
        "utc_started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        deadline = started + float(args.wait_seconds)
        if not token:
            print(f"waiting up to {args.wait_seconds:.0f} s for Enable on "
                  f"'{appinfo['display_name']}' in Roon Settings -> "
                  f"Extensions", flush=True)
        last = 0.0
        while not api.ready and time.monotonic() < deadline:
            time.sleep(0.5)
            now = time.monotonic() - started
            if now - last >= 30.0:
                last = now
                print(f"  not enabled yet, {now:.0f} s elapsed", flush=True)
        result["enabled_wait_s"] = round(time.monotonic() - started, 3)
        result["registered"] = bool(api.ready)
        if not api.ready:
            print(f"NOT ENABLED after {result['enabled_wait_s']:.0f} s", flush=True)
            return 3
        print(f"registered after {result['enabled_wait_s']:.1f} s", flush=True)

        zones = api.zones or {}
        names = sorted(str(z.get("display_name") or "") for z in zones.values())
        names = [n for n in names if n]
        result["zones_offered"] = names
        wanted = env.get(MUSIC_ZONE_KEY) or ZONE_DEFAULT
        result["zone_wanted"] = wanted
        zone, err = resolve_zone(wanted, names)
        result["zone_resolved"] = zone
        result["zone_error"] = red(err) if err else ""
        if not zone:
            print(f"FAILED: {red(err)}", flush=True)
            return 4
        zid = next((zi for zi, row in zones.items()
                    if str(row.get("display_name") or "") == zone), None)
        base = {"hierarchy": SEARCH_HIERARCHY, "zone_or_output_id": zid,
                "multi_session_key": str(zid)}
        load = {**base, "offset": 0, "count": BROWSE_PAGE}

        calls: list[dict[str, Any]] = []

        def one(name: str, browse_opts: dict[str, Any],
                load_opts: dict[str, Any] | None = None,
                ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
            """One browse + one load, recorded. Returns (record, raw items).

            **A `None` FROM `browse_browse` IS A LOST ANSWER, NOT AN ANSWER.**
            `roonapi` 0.1.6's `_request` polls 50 x 0.05 s and then returns
            `None` while the core may still be working, so a `browse_load`
            straight after it reads WHATEVER IS STILL ON THE STACK -- the
            previous page, which reads exactly like a page that came back
            empty. Run 1 of this probe lost its `input` category page that
            way. So a `None` is followed by a SECOND browse recorded as a
            second browse, with its own elapsed, and `browse_answered` stays
            False for the first.
            """
            t0 = time.monotonic()
            browsed = api.browse_browse(dict(browse_opts))
            t1 = time.monotonic()
            retry: dict[str, Any] = {}
            if browsed is None:
                r0 = time.monotonic()
                browsed = api.browse_browse(dict(browse_opts))
                r1 = time.monotonic()
                retry = {"browse_first_lost_to_poll": True,
                         "browse_retry_ms": round((r1 - r0) * 1000, 1),
                         "browse_retry_answered": browsed is not None}
                t1 = r1
            loaded = api.browse_load(dict(load_opts or load))
            t2 = time.monotonic()
            rec = {"call": name,
                   "browse_opts_keys": sorted(browse_opts.keys()),
                   "browse_ms": round((t1 - t0) * 1000, 1),
                   "load_ms": round((t2 - t1) * 1000, 1),
                   "browse_hit_poll_budget": (t1 - t0) >= POLL_BUDGET_S,
                   "load_hit_poll_budget": (t2 - t1) >= POLL_BUDGET_S,
                   **retry,
                   **page_record(browsed, loaded, red=red)}
            calls.append(rec)
            print(f"  {name}: list.title={rec.get('load_list_title')!r} "
                  f"count={rec.get('load_list_count')} "
                  f"items={rec.get('load_items_returned')} "
                  f"titles={[i['title'] for i in rec.get('items') or []]} "
                  f"browse={rec['browse_ms']}ms load={rec['load_ms']}ms"
                  f"{' RETRIED' if retry else ''}", flush=True)
            raw = [i for i in ((loaded or {}).get("items") or [])
                   if isinstance(i, dict)]
            return rec, raw

        # 1. the root of the search hierarchy, no input at all.
        one("1_root_no_input", {**base, "pop_all": True, "count": BROWSE_PAGE})

        # 2. the category page, the field Roon's browse API documents.
        two, two_raw = one("2_input", {**base, "pop_all": True,
                                      "count": BROWSE_PAGE,
                                      "input": args.query})

        # 3. THE CONTROL: the field the live adapter sends today. One query,
        #    one session, one core; the only difference is the field NAME.
        one("3_search_input", {**base, "pop_all": True, "count": BROWSE_PAGE,
                               "search_input": args.query})

        # 2b. (3) sent `pop_all` and reset the stack, so (2)'s page is re-taken
        #     before (4) enters it. Recorded as its own call, not as a side
        #     effect: the headings are the measurement and a page nobody wrote
        #     down is not one.
        two_b, two_b_raw = one("2b_input_retake",
                               {**base, "pop_all": True, "count": BROWSE_PAGE,
                                "input": args.query})

        #: **THE FOUR `SEARCH_CATEGORY` TITLES, AGAINST THE CORE'S OWN WORDS**
        #: (256 step 3b left all four unobserved). Exact equality, because
        #: that is what `_category` does -- case-insensitively, nothing
        #: cleverer -- so a near miss is a miss.
        observed = [str(i.get("title") or "") for i in (two_b_raw or two_raw)
                    if i.get("title")]
        result["category_page_titles"] = [red(t) for t in observed]
        folded = {t.strip().lower() for t in observed}
        result["search_category_check"] = {
            kind: {"ours": want, "matched": want.lower() in folded}
            for kind, want in sorted(SEARCH_CATEGORY.items())
        }

        # 4. the artists heading from (2), entered and `load`ed.
        wanted_head = "artist"
        head_key = None
        head_title = ""
        for item in (two_b_raw or two_raw):
            title = str(item.get("title") or "")
            if wanted_head in title.strip().lower():
                head_key, head_title = item.get("item_key"), title
                break
        result["artists_heading_title"] = red(head_title) if head_title else None
        if head_key is None:
            result["artists_heading_found"] = False
            print("  4_artists: NO heading whose title contains "
                  f"{wanted_head!r}; nothing entered", flush=True)
        else:
            result["artists_heading_found"] = True
            rec, _ = one("4_artists", {**base, "item_key": head_key})
            titles = [i.get("title") or "" for i in rec.get("items") or []]
            hit = [t for t in titles
                   if args.query.strip().lower() in str(t).strip().lower()]
            rec["query_present_in_titles"] = bool(hit)
            rec["query_matching_titles"] = hit
            print(f"  4_artists: {args.query} present={bool(hit)}", flush=True)

        result["calls"] = calls
        result["utc_finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return 0
    finally:
        try:
            api.stop()
        except Exception:  # noqa: BLE001 - a probe closing its socket is not news
            pass
        result.setdefault("utc_finished",
                          time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        path = out / "probe_search.json"
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(f"wrote {path} ({path.stat().st_size} bytes)", flush=True)


if __name__ == "__main__":
    sys.exit(main())
