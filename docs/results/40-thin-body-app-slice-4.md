# Task 40 results: the shell as the robot's app, and the phase's close

Brief: `docs/tasks/40-thin-body-app-slice-4.md` at `254a454`. Raw under
`bench/40/gx10-1/`. Started 2026-09-16T02:08:42Z (gx10-1 UTC).

**The robot at this slice's start**: `body` **0.5.1** (installed
2026-09-15 23:05:07Z, sha256 `9cca2baf…d47d9b`), the shell is the running app
with motion, camera and audio on and the camera's jpeg sink at 15 fps, the
self-heal is disarmed, and the `.env` carries four `BODY_*` keys at 12,999
bytes, sha256 `919074db…`.

---

## E.3 carried forward: the inherited number, and the file it was cited from

**Taken first because it is a read and costs nothing**, and because results 39's
close named it the one inherited figure nobody had ever checked: *"whether the
256 ms dmix patch is still on `/etc/asound.conf`"* — the number every buffer
argument in results 39 Part D rests on.

**`/etc/asound.conf` DOES NOT EXIST on the robot.**

    ssh pollen@10.0.0.43 'ls -l /etc/asound.conf'
    ls: cannot access '/etc/asound.conf': No such file or directory

The configuration is in **`~/.asoundrc`** (i.e. `/home/pollen/.asoundrc`), and
**the number is right**:

| device | type | `period_size` | `buffer_size` | `rate` | buffer in ms |
|---|---|---|---|---|---|
| `reachymini_audio_sink` | `dmix` | 1024 | 4096 | 16000 | **256.0** |
| `reachymini_audio_src` | `dsnoop` | 1024 | 4096 | 16000 | **256.0** |

4096 frames ÷ 16000 Hz = **256 ms** exactly, and the period is 64 ms. Both the
sink the shell writes to and the source it reads from are the shared-access
plugins, not `hw:0,0` direct — which is what lets the daemon and the app hold
the device at once, and is the mechanism behind the old app's *"already
present in apps_venv"* audio arrangement.

**So the figure was correct and its citation was not**, which is the part worth
recording. Nobody had opened the file; had the number been wrong, the citation
would never have caught it, because the path it named has never existed on this
robot. An inherited number cited from a file that is not there is a reader with
no writer wearing a filename — the slice's own fault family, found one more time
in its own prose.

**Also read, and it changes nothing here but is worth knowing**: ALSA on this Pi
also carries PipeWire's drop-ins (`/etc/alsa/conf.d/50-pipewire.conf` and
`99-pipewire-default.conf`), while `~/.asoundrc` sets `pcm.!default` to
`hw:0,0` directly. The shell never asks for `default` — it names
`reachymini_audio_src` and `reachymini_audio_sink` explicitly
(`config.py`'s `mic_device`/`speaker_device`) — so the default's disagreement
with PipeWire is not on any path the shell uses. It would be on the path of
anything that opened `default`.
