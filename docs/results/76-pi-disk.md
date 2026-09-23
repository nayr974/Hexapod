# Task 76: the Pi's disk — 91 % to 56 %, and one error that a restart caught

Box: **gx10-1** (acting on the Pi over `ssh pollen@10.0.0.43`, and reading
`192.168.88.2` for the daemon's app status and the camera).
Written 2026-09-23. Every write in this task was taken on **Ryan's own words
typed into the worker's terminal**, quoted below at the step they authorised.

## Why this task existed

The Pi was found at **91 % full (1.3 G free of 14 G)** during the body 0.8.1
deploy (results 73). `docs/results/39` records the hazard in its own words —
dropping `--no-deps` on a 91 %-full disk is how a half-installed venv happens —
written as though 91 % were a historical condition. It was the current one.

## His authorisations, verbatim and in order

1. *"Remove the rrrobot app from the Pi. I accept that body's wheel is then the
   only way back."*
2. *"let's remove the orphaned dependencies. Where is the bulk of the space
   coming from otherwise?"*
3. *"remove the caches"*

The first was given only after the fallback consequence was put to him: removing
the RRRobot app removes the robot's fallback app (results 37 B.1.7 records
`start-app/rrrobot` as the way back), and results 09 Part D records that a
deploy can leave the robot with NO app running — which had happened forty-three
seconds earlier that day at 16:16:42Z, when `current-app-status` returned a bare
`null`. He accepted that consequence explicitly.

## The four readings

    16:58:03Z   start                      12G used, 1.3G free   91 %
    17:00:xxZ   after the RRRobot app      12G used, 1.3G free   91 %   (~6 MB)
    17:08:xxZ   after 70 orphan dists      11G used, 2.8G free   80 %
    17:12:xxZ   after the uv + pip caches  7.3G used, 5.9G free  56 %

    apps_venv   1892 MB -> 391 MB
    .cache      4.1 G   -> 450 M

## Where the space actually was

The app was never the space. Measured before anything was removed:

    /home   4.3G   (4.0G of it /home/pollen/.cache: uv 2.4G, pip 1.3G)
    /usr    3.0G   system
    /venvs  1.8G   apps_venv 1.9G, mini_daemon 289M
    /var    1.6G   of which /var/swap 1.3G
    /opt    483M   gst-plugins-rs 437M
    /restore 475M

## B.3 — the RRRobot app, by the daemon's own route

A.3 first, **from the installed tree and not from the packaging promise**:
sixteen files under `body/` mention rrrobot and all sixteen are provenance in
docstrings ("Lifted from the old app's `robot/src/rrrobot/eyes.py`", "Carried
verbatim from `rrrobot/config.py:513-546`"). **Zero import statements, zero
dynamic imports**, and `body` imported cleanly with `rrrobot` blocked on
`sys.meta_path`.

`GET /api/apps/startup-app` read `{"startup_app":"body"}` **before** the
removal, so boot was never at risk. Removal was `POST
/api/apps/remove/rrrobot` — the mirror of install, never `rm` on a guess. Job
status `done`: *"Uninstalling 'rrrobot' from shared venv at /venvs/apps_venv …
uv pip uninstall … Uninstalled 1 package in 96ms … Successfully uninstalled
'rrrobot'"*.

**It reclaimed ~6 MB.** The dependencies it had pulled are where the space was,
and the daemon's remove correctly does not touch them.

One live reference survives and is recorded rather than changed:
`body/shell/config.py:101` `DEFAULT_PREVIOUS_APP = "rrrobot"`, "the app the
way-back route restarts", read by `httpapi.py:416`. It is repointable with no
code change via `BODY_PREVIOUS_APP` (`config.py:674`). Left as it is; Ryan was
told.

## The orphan set, and how it was measured twice

Closure over declared dependencies from roots `body` and `reachy-mini`: 139
installed distributions, 76 in the closure, **70 orphans**. Names in
`bench/76/gx10-1/orphans-removed-2026-09-23.txt`.

The first size reading said **2,381 MB of orphans inside a 1,892 MB venv**,
which is impossible — it matched both the hyphenated and underscored directory
spellings and double-counted. Re-measured from each distribution's own file
record with a `seen` set: **19,604 unique files, 1,447 MB**, which reconciles.
A number that does not reconcile against its own container is a broken reader,
and it was caught by checking the container.

## THE ERROR: `sounddevice` was removed, and why a restart was the only proof

**The closure was computed over DECLARED dependencies.** `body` declares
`Requires-Dist: 0` on purpose — results 39 records `dependencies = []` as the
packaging rule, with the robot's own venv expected to provide what the wheel
would otherwise pull. So `sounddevice` was not in any declared closure and fell
into the orphan set. **Body is the robot's audio.** The worker had listed
body's real third-party imports — `sounddevice`, `serial`, `gi`, `reachy_mini`
— an hour earlier and did not use them as roots.

It did not fail immediately, and that is the dangerous part: the running
process held the deleted inodes open, and all 39 body submodules still
imported, because the `sounddevice` import is guarded. **It would have
surfaced on the next reboot — with the RRRobot fallback already gone.**

Recovery, in order:

    - detected by checking body's REAL imports one by one after the removal,
      not by any failure
    - `/opt/uv/uv pip install --python /venvs/apps_venv/bin/python sounddevice`
      -> sounddevice 0.5.6, cffi, pycparser, **from the local uv cache, which
      still existed at that moment**
    - re-verified: every one of body's real imports OK; all 39 submodules
      imported with nothing blocked; `body.shell.audio` imports and
      `sd.query_devices()` shows 1 output device
    - **STEP LINE — app restart, 17:10:59Z**: `POST
      /api/apps/restart-current-app`, taken deliberately to prove the venv
      rather than leave a latent failure for a reboot nobody would be watching.
      State `starting` -> `running`; its HTTP server answered at t+6 s (the
      first poll at t+3 s read camera 000 and an unparseable `/status`, which
      was the server not yet listening, not a fault).
    - after: body 0.8.1, link connected, identity_verified, camera 200, 9 sfx
      banks, beeps on, 4 head-link sockets.

**The rule, and it is now in CLAUDE.md:** a closure over declared dependencies
is not a closure over imports, and a package that declares none is exactly the
case where the two differ. Roots are the names a package actually imports, read
from its source.

**Order note that saved it:** the caches were cleared AFTER the venv work, so
the reinstall was local. Had the order been reversed, recovering `sounddevice`
would have needed the network.

## A second reader fault, caught before it was reported

`du -shx ~/.cache/*` returned a list showing 147 M and **no uv or pip entries**,
which reads as "the caches are already gone". They were 2.4 G and 1.3 G; the
command had hit its timeout mid-walk and the output was truncated. Each path
was checked by name before the absence was believed. Same shape as the phantom
outage earlier that day: a truncated or mis-scoped reader producing a
plausible negative.

## Left in place deliberately

- `.cache/huggingface` **131 M** — NOT a package cache. Holds
  `models--freddyaboulton--silero-vad` and a conversation-app space, and
  `HF_HOME` points at it in the app venv's `.env`. Removing it is a model
  re-download over the network, a different risk from clearing a build cache,
  for 3.5 % of the win.
- `.cache/livekit-eou` **318 M** — the EOU model, same reasoning.
- `/var/swap` 1.3 G, `/usr` 3.0 G, `/opt/gst-plugins-rs` 437 M — system.

## The way back

**Body 0.8.0's wheel only.** The RRRobot fallback app is gone by Ryan's
decision, stated in his own words above. `body/env/wheels/body-0.8.0-py3-none-any.whl`
is on gx10-1; the install route is results 73's hand sequence (scp, `pip
install --force-reinstall --no-deps`, the daemon's two-call stop and start,
`pip show body`). **`make robot-deploy` is NOT that route** — it deploys
RRRobot's app and is recorded as the wrong verb in results 73 §10.

The 70 removed names are in `bench/76/gx10-1/` so the set is reproducible; they
reinstall from the network, which the disk now has room for.

## Final state

    7.3G used, 5.9G free, 56 %
    body 0.8.1 running, error None, camera 200, link connected,
    identity_verified, 9 sfx banks, beeps on, 4 head-link sockets
