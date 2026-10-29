#!/usr/bin/env python
"""290 step 2: a READ-ONLY walk of what the core offers under an album and a track.

**NOTHING PLAYS.** There is no transport, volume, queue or play call anywhere in
this file, and the one rule that makes the walk safe is mechanical rather than
careful: `_browse_guard` refuses to issue a browse for any item whose `hint` is
`action`, and refuses any hint outside `BROWSE_SAFE_HINTS` as well. **Browsing
an `action` item is the play**, so an item that would start music is recorded
and left alone. An item whose hint cannot be read before the browse is recorded
UNRESOLVED with its reason and not browsed. The refusal count and every refused
item ride in the record, because a guard that never fired is not evidence.

**WHY THE WALK.** `RoonAdapter.play_key` (`brain/src/brain/integrations/roon.py`,
blob `d7901426` as live on 2026-10-26, `play_key` by symbol) browses the key a
search returned, loads, and expects the first item to be an `action_list` (then
browses into it and expects an `action`) or an `action` already. That expectation
is a design read of Roon's browse API and has never been checked against Ryan's
core: every `roon_play` in the record has failed. This probe records the titles,
subtitles and hints the core actually offers at each of those levels, so the
expectation can be compared with it line for line and gx10-2 can build from a
recorded page instead of a guess.

**WHY A SEPARATE EXTENSION.** Two sockets under one `extension_id` against one
core is a race with the live robot, and the robot's music link is not a bench
(286 section 1.2). So this registers its OWN extension
(`ca.ctrlaltdelight.hexapod-probe`, shown in Roon as "Hexapod probe"), no token,
and waits for Ryan's Enable click if the core has forgotten it. There is no
brain-token fallback here at all: 286 needed one inside an announced outage and
this task takes no outage.

**WHAT IS NEVER PRINTED.** The core's address and any minted token. The address
is read by the brain's own non-executing parser and redacted out of every line
this script emits, exception text included. No `item_key` reaches the record: a
key is scoped to the session that issued it and is of no use afterwards.

**THE CONTROL THAT NOTHING PLAYED.** Every zone's `state`, `title` and `artist`
are recorded before the walk and again after it, from the core's own zone feed.

Run from the live venv, in a worktree:
    UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv UV_NO_SYNC=1 \
    PYTHONPATH=<wt>/brain/src:<wt>/perception/src:<wt>/mind/src:<wt>/body/src \
    /home/ryan/Repos/Hexapod/.venv/bin/python \
        bench/290/gx10-1/probe_play_walk.py --out <dir> [--query Ninajirachi]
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

#: BRIEF 290's 06:26Z AMENDMENT, ITEM 2: ONE CLICK MUST LAST.
#:
#: The first version of this probe paired with `token=None` on every run, so
#: every run needed a fresh Enable click in Roon Settings -> Extensions, and
#: step 4's album read died on exactly that (results 290 section 5.6: 180 s,
#: `api.ready` false, exit 3, 0 browses). `RoonApi.token` is the registration
#: token the core hands back; persisted here and passed on the next run, the
#: approval survives the process.
#:
#: NOT UNDER THE REPO AND NEVER PRINTED. The path is the one the amendment
#: names, beside the brain's own `roon/token`; the file is written 0600; only
#: the SOURCE ("file" / "pairing") and a boolean reach the record, never the
#: value and never its length.
PROBE_TOKEN_PATH = pathlib.Path("~/.local/state/hexapod/roon-probe-token")


def read_probe_token(path: pathlib.Path = PROBE_TOKEN_PATH) -> str | None:
    """The persisted token, or `None`. A missing file is the normal first run."""
    p = path.expanduser()
    try:
        text = p.read_text().strip()
    except OSError:
        return None
    return text or None


def write_probe_token(token: object, path: pathlib.Path = PROBE_TOKEN_PATH
                      ) -> bool:
    """Persist the token 0600. Returns whether a write happened."""
    text = str(token or "").strip()
    if not text:
        return False
    p = path.expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text + "\n")
    p.chmod(0o600)
    return True


#: `roonapi` 0.1.6 `_request` polls 50 x 0.05 s and then returns `None` while
#: the core may still be working (286 section 1.4). A page is browse + load, so
#: a silent core costs ~5.0 s per page. Noted per call.
POLL_BUDGET_S = 2.5

#: **THE HARD LINE.** A browse is issued only for an item whose hint is one of
#: these. `action` is deliberately absent: browsing an `action` item is the
#: play. An unknown hint is also refused -- a hint nothing has explained is not
#: a hint this probe is willing to navigate on Ryan's behalf at six in the
#: morning.
BROWSE_SAFE_HINTS = frozenset({"", "list", "action_list"})
HINT_ACTION = "action"

FIELDS = ("title", "subtitle", "hint", "input_prompt")

#: Set by the dry run to a factory taking (appinfo, token, host, port) and
#: returning a stand-in. `None` means the real `roonapi.RoonApi`.
API_FACTORY: Any = None


class PlaybackRefused(Exception):
    """Raised instead of browsing an item that would start music."""


class Redactor:
    """Replace the core's address with a placeholder in every string emitted."""

    def __init__(self, *secrets: str) -> None:
        self._secrets = tuple(s for s in secrets if s and len(s) > 2)

    def __call__(self, text: object) -> str:
        out = " ".join(str(text).split())
        for secret in self._secrets:
            out = out.replace(secret, "<core>")
        return out


def _hint(item: Any) -> str:
    return str((item or {}).get("hint") or "").strip().lower()


def _browse_guard(item: Any) -> tuple[bool, str]:
    """May this item be browsed? `(allowed, reason)`; the reason is recorded.

    The gate is on the hint and nothing else, and it fails CLOSED: an item with
    no readable hint is refused, not browsed hopefully.
    """
    if not isinstance(item, dict):
        return False, "the item is not a mapping, so its hint cannot be read"
    hint = _hint(item)
    if hint == HINT_ACTION:
        return False, (f"hint {hint!r}: browsing an action item IS the play, "
                       f"and nothing plays tonight")
    if hint not in BROWSE_SAFE_HINTS:
        return False, (f"hint {hint!r} is outside the safe set "
                       f"{sorted(BROWSE_SAFE_HINTS)}; refused unresolved")
    return True, f"hint {hint!r} is read-only navigation"


def items_record(loaded: Any, *, red: Redactor) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in (loaded or {}).get("items") or []:
        if not isinstance(item, dict):
            continue
        out.append({f: (red(item.get(f)) if item.get(f) is not None else None)
                    for f in FIELDS})
    return out


def page_record(browsed: Any, loaded: Any, *, red: Redactor) -> dict[str, Any]:
    """`list.*` and the items' four fields. Titles only; never an `item_key`."""
    rec: dict[str, Any] = {}
    if isinstance(browsed, dict):
        rec["browse_answered"] = True
        rec["browse_action"] = red(browsed.get("action") or "")
        blist = browsed.get("list")
        if isinstance(blist, dict):
            rec["browse_list_title"] = red(blist.get("title") or "")
            rec["browse_list_count"] = blist.get("count")
            rec["browse_list_level"] = blist.get("level")
            rec["browse_list_hint"] = red(blist.get("hint") or "")
            rec["browse_list_subtitle"] = red(blist.get("subtitle") or "")
    else:
        rec["browse_answered"] = False
    if isinstance(loaded, dict):
        rec["load_answered"] = True
        llist = loaded.get("list")
        if isinstance(llist, dict):
            rec["load_list_title"] = red(llist.get("title") or "")
            rec["load_list_count"] = llist.get("count")
            rec["load_list_level"] = llist.get("level")
            rec["load_list_hint"] = red(llist.get("hint") or "")
        items = loaded.get("items") or []
        rec["load_items_returned"] = len(items)
        rec["items"] = items_record(loaded, red=red)
    else:
        rec["load_answered"] = False
        rec["load_items_returned"] = None
        rec["items"] = []
    return rec


def zone_snapshot(api: Any, *, red: Redactor) -> list[dict[str, Any]]:
    """Every zone's state/title/artist: the control that nothing played."""
    rows = []
    for row in (getattr(api, "zones", None) or {}).values():
        now = (row.get("now_playing") or {}).get("three_line") or {}
        rows.append({
            "zone": red(row.get("display_name") or ""),
            "state": red(row.get("state") or ""),
            "title": red(now.get("line1") or ""),
            "artist": red(now.get("line2") or ""),
        })
    return sorted(rows, key=lambda r: r["zone"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, help="output directory (created)")
    ap.add_argument("--query", default="Ninajirachi")
    ap.add_argument("--wait-seconds", type=float, default=420.0,
                    help="how long to wait for Enable on 'Hexapod probe'")
    args = ap.parse_args(argv)

    out = pathlib.Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    import brain
    here = str(pathlib.Path(__file__).resolve().parents[3])
    assert brain.__file__.startswith(here + "/"), (
        f"brain is imported from {brain.__file__}, not from {here}")

    from brain.integrations.roon import (
        BROWSE_PAGE,
        MUSIC_ZONE_KEY,
        SEARCH_CATEGORY,
        SEARCH_HIERARCHY,
        ZONE_DEFAULT,
        install_keepalive_fix,
        resolve_zone,
        split_core,
    )
    from brain.integrations.secrets import load_integration_env

    env = load_integration_env()
    core = env.get("ROON_CORE")
    if not core:
        print("FAILED: ROON_CORE is absent from the integrations env", flush=True)
        return 2
    host, port = split_core(core)
    red = Redactor(core, host, f"{host}:{port}", f"ws://{host}:{port}/api")
    print(f"core: set (address redacted); port_is_default={port == 9330}",
          flush=True)
    print(f"brain imported from {brain.__file__}", flush=True)

    install_keepalive_fix()
    factory = API_FACTORY
    if factory is None:
        from roonapi import RoonApi

        def factory(appinfo: Any, token: Any, h: Any, p: Any) -> Any:  # noqa: ANN401
            return RoonApi(appinfo, token, h, p, blocking_init=False)

    started = time.monotonic()
    saved_token = read_probe_token()
    try:
        api = factory(PROBE_EXTENSION, saved_token, host, port)
    except Exception as exc:  # noqa: BLE001
        print(f"FAILED: RoonApi construction: {type(exc).__name__}: {red(exc)}",
              flush=True)
        return 2

    result: dict[str, Any] = {
        "task": "290 step 2",
        "box": "gx10-1",
        "agent": "task-290 subagent (claude opus 5), gx10-1",
        "extension_id": PROBE_EXTENSION["extension_id"],
        "display_name": PROBE_EXTENSION["display_name"],
        "token_source": ("file" if saved_token else "pairing (no token)"),
        "token_path": str(PROBE_TOKEN_PATH),
        "query": args.query,
        "poll_budget_s": POLL_BUDGET_S,
        "browse_safe_hints": sorted(BROWSE_SAFE_HINTS),
        "utc_started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "browses_issued": 0,
        "browses_refused": [],
        "walks": [],
    }
    calls: list[dict[str, Any]] = []
    try:
        deadline = started + float(args.wait_seconds)
        print(f"waiting up to {args.wait_seconds:.0f} s for Enable on "
              f"'{PROBE_EXTENSION['display_name']}' in Roon Settings -> "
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
            print(f"NOT ENABLED after {result['enabled_wait_s']:.0f} s: the "
                  f"probe extension is the boundary and nothing is routed "
                  f"around it", flush=True)
            return 3
        print(f"registered after {result['enabled_wait_s']:.1f} s", flush=True)
        #: AMENDMENT ITEM 2. Persist whatever the core handed back, so the
        #: next run needs no click. The VALUE never reaches stdout or the
        #: record -- only this boolean and the source above.
        result["token_written"] = write_probe_token(getattr(api, "token", None))
        print(f"  token persisted: {result['token_written']} "
              f"(path {PROBE_TOKEN_PATH}, 0600, value never printed)",
              flush=True)

        result["zones_before"] = zone_snapshot(api, red=red)
        zones = api.zones or {}
        names = [n for n in sorted(str(z.get("display_name") or "")
                                   for z in zones.values()) if n]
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
        load_opts = {**base, "offset": 0, "count": BROWSE_PAGE}

        def one(name: str, browse_opts: dict[str, Any],
                ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
            """One browse + one load, recorded. Returns (record, raw items).

            **A `None` FROM `browse_browse` IS A LOST ANSWER, NOT AN ANSWER**
            (286 sections 1.4 and 1.8): `roonapi` abandons its poll at 2.5 s
            while the core may still be working, and the `browse_load` after it
            reads whatever is still on the stack. So a `None` is followed by a
            SECOND browse, recorded as a second browse with its own elapsed,
            and `browse_answered` stays False for the first. A retry of a
            read-only navigation cannot start anything.
            """
            result["browses_issued"] += 1
            t0 = time.monotonic()
            browsed = api.browse_browse(dict(browse_opts))
            t1 = time.monotonic()
            retry: dict[str, Any] = {}
            if browsed is None:
                result["browses_issued"] += 1
                r0 = time.monotonic()
                browsed = api.browse_browse(dict(browse_opts))
                r1 = time.monotonic()
                retry = {"browse_first_lost_to_poll": True,
                         "browse_retry_ms": round((r1 - r0) * 1000, 1),
                         "browse_retry_answered": browsed is not None}
                t1 = r1
            loaded = api.browse_load(dict(load_opts))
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
            print(f"  {name}: list={rec.get('load_list_title')!r} "
                  f"count={rec.get('load_list_count')} "
                  f"items={rec.get('load_items_returned')} "
                  f"hints={[i['hint'] for i in rec['items']]} "
                  f"titles={[i['title'] for i in rec['items']]} "
                  f"browse={rec['browse_ms']}ms load={rec['load_ms']}ms"
                  f"{' RETRIED' if retry else ''}", flush=True)
            return rec, [i for i in ((loaded or {}).get("items") or [])
                         if isinstance(i, dict)]

        def enter(name: str, item: Any, where: str) -> tuple[dict[str, Any] | None,
                                                             list[dict[str, Any]]]:
            """Browse one item, but ONLY past `_browse_guard`."""
            allowed, reason = _browse_guard(item)
            if not allowed:
                entry = {"call": name, "where": where,
                         "title": red((item or {}).get("title") or ""),
                         "subtitle": red((item or {}).get("subtitle") or ""),
                         "hint": _hint(item) or None,
                         "refused_because": reason}
                result["browses_refused"].append(entry)
                print(f"  {name}: REFUSED, not browsed -- "
                      f"{entry['title']!r}, {reason}", flush=True)
                return None, []
            return one(name, {**base, "item_key": item.get("item_key")})

        def search_page(name: str) -> list[dict[str, Any]]:
            """The category page: `input`, the field Roon documents (286 1.6)."""
            _, raw = one(name, {**base, "pop_all": True,
                                "count": BROWSE_PAGE, "input": args.query})
            return raw

        def do_walk(kind: str, tag: str) -> dict[str, Any]:
            """The heading -> first item -> its level -> its actions, read-only."""
            want = SEARCH_CATEGORY[kind]
            rec: dict[str, Any] = {"kind": kind, "heading_wanted": want}
            raw = search_page(f"{tag}_0_search_page")
            rec["search_page_titles"] = [str(i.get("title") or "") for i in raw]
            head = next((i for i in raw
                         if str(i.get("title") or "").strip().lower()
                         == want.lower()), None)
            if head is None:
                rec["heading_found"] = False
                rec["unresolved"] = (
                    f"the core's search page offered no {want!r} heading; "
                    f"it offered: "
                    f"{', '.join(sorted(rec['search_page_titles'])) or '(nothing)'}")
                print(f"  {tag}: no {want!r} heading; {rec['unresolved']}",
                      flush=True)
                return rec
            rec["heading_found"] = True
            rec["heading_title"] = red(head.get("title") or "")
            rec["heading_subtitle"] = red(head.get("subtitle") or "")
            rec["heading_hint"] = _hint(head) or None
            page, raw = enter(f"{tag}_1_heading", head, f"the {want!r} heading")
            if page is None:
                rec["unresolved"] = (
                    f"the {want!r} heading was not browsed: "
                    f"{result['browses_refused'][-1]['refused_because']}")
                return rec
            rec["heading_page"] = page
            first = raw[0] if raw else None
            if first is None:
                rec["unresolved"] = (
                    f"the {want!r} heading loaded no items "
                    f"(load_answered={page.get('load_answered')}); there is no "
                    f"first item to walk")
                print(f"  {tag}: {rec['unresolved']}", flush=True)
                return rec
            rec["first_item"] = {f: (red(first.get(f))
                                     if first.get(f) is not None else None)
                                 for f in FIELDS}
            lvl1, raw1 = enter(f"{tag}_2_first_item", first,
                               f"the first item under {want!r}")
            if lvl1 is None:
                rec["unresolved"] = (
                    "the first item was not browsed: "
                    f"{result['browses_refused'][-1]['refused_because']}")
                return rec
            rec["first_item_page"] = lvl1
            head1 = raw1[0] if raw1 else None
            rec["first_item_first_hint"] = _hint(head1) or None
            if head1 is not None and _hint(head1) == "action_list":
                lvl2, raw2 = enter(f"{tag}_3_action_list", head1,
                                   "the action_list under the first item")
                if lvl2 is None:
                    rec["unresolved"] = (
                        "the action_list was not browsed: "
                        f"{result['browses_refused'][-1]['refused_because']}")
                    return rec
                rec["action_list_page"] = lvl2
                rec["action_titles"] = [i["title"] for i in lvl2["items"]]
                rec["action_hints"] = [i["hint"] for i in lvl2["items"]]
            elif head1 is not None and _hint(head1) == "list":
                #: RESULTS 290 SECTION 2.10, THE ONE READ STEP 4 OWES. The
                #: album's level-2 page repeats the album with hint `list`,
                #: so the three agreeing runs of 2.7 stopped here and
                #: `action_titles`/`action_hints` are null on the album walk:
                #: the core was never asked what sits BELOW it. One more
                #: descent, and the SAME hard line -- `enter` runs
                #: `_browse_guard`, so an item with hint `action` is still
                #: refused and never browsed.
                lvl2, raw2 = enter(f"{tag}_3_repeat_list", head1,
                                   "the repeated 'list' item under the first item")
                if lvl2 is None:
                    rec["unresolved"] = (
                        "the repeated 'list' item was not browsed: "
                        f"{result['browses_refused'][-1]['refused_because']}")
                    return rec
                rec["level3_page"] = lvl2
                rec["level3_titles"] = [i["title"] for i in lvl2["items"]]
                rec["level3_hints"] = [i["hint"] for i in lvl2["items"]]
                head2 = raw2[0] if raw2 else None
                rec["level3_first_hint"] = _hint(head2) or None
                if head2 is not None and _hint(head2) == "action_list":
                    #: 2.10 point 2: an `action_list` at level 3 is browsed
                    #: ONE level and its actions recorded. STOP THERE.
                    lvl3, _raw3 = enter(f"{tag}_4_action_list", head2,
                                        "the action_list at level 3")
                    if lvl3 is None:
                        rec["unresolved"] = (
                            "the level-3 action_list was not browsed: "
                            f"{result['browses_refused'][-1]['refused_because']}")
                        return rec
                    rec["action_list_page"] = lvl3
                    rec["action_titles"] = [i["title"] for i in lvl3["items"]]
                    rec["action_hints"] = [i["hint"] for i in lvl3["items"]]
            #: **STOP.** Whatever stands here -- an `action`, or an
            #: `action_list`'s actions -- is what `play_key` would browse to
            #: start the music, and this probe does not browse it.
            rec["stopped_before"] = "any item with hint 'action'"
            return rec

        for kind, tag in (("album", "album"), ("track", "track")):
            result["walks"].append(do_walk(kind, tag))

        result["zones_after"] = zone_snapshot(api, red=red)
        result["nothing_played"] = (result["zones_before"]
                                    == result["zones_after"])
        result["action_items_browsed"] = 0
        result["utc_finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                               time.gmtime())
        return 0
    finally:
        try:
            api.stop()
        except Exception:  # noqa: BLE001 - a probe closing its socket is not news
            pass
        result["calls"] = calls
        result.setdefault("utc_finished",
                          time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        path = out / "probe_play_walk.json"
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(f"wrote {path} ({path.stat().st_size} bytes)", flush=True)
        print(f"browses issued {result['browses_issued']}, "
              f"refused {len(result['browses_refused'])}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
