#!/usr/bin/env python3
"""Print the reflective job table from the code, not from the prose.

    uv run python bench/18/partC/job-table.py >> bench/18/partC/00-job-table.md
"""
from __future__ import annotations

from brain.mind_loop import reflective as r

from mind import belief, loom, predict, preoccupation, replay, reverie

CAPS = {
    "mind_loom": f"{loom.ARM_CAP} live arms",
    "mind_reverie": f"{reverie.ARM_CAP} live arms",
    "mind_preoccupation": f"{preoccupation.MAX_ALIVE} alive concerns",
    "mind_curiosity_decay": "8 durable / 10 reflective / 10 ephemeral",
    "mind_writeback": f"{__import__('mind.residents', fromlist=['x']).PENDING_CAP} pending",
}
KNOBS = {
    "mind_predict": ("BRAIN_MIND_PREDICT", r.ReflectiveConfig.predict),
    "mind_loom": ("BRAIN_MIND_LOOM", loom.ENABLED_DEFAULT),
    "mind_reverie": ("BRAIN_MIND_REVERIE", reverie.ENABLED_DEFAULT),
    "mind_replay": ("BRAIN_MIND_REPLAY", replay.ENABLED_DEFAULT),
    "mind_preoccupation": ("BRAIN_MIND_PREOCCUPATION", preoccupation.ENABLED_DEFAULT),
    "mind_belief": ("BRAIN_MIND_BELIEF", belief.ENABLED_DEFAULT),
    "mind_curiosity_decay": ("BRAIN_MIND_CURIOSITY_DECAY", True),
    "mind_rest_beats": ("BRAIN_MIND_REST_BEATS", True),
    "mind_writeback": ("BRAIN_MIND_WRITEBACK", True),
}
TIERS = {
    "mind_predict": (predict.TIER, predict.PRIORITY),
    "mind_loom": (loom.TIER, loom.PRIORITY),
    "mind_reverie": (reverie.TIER, reverie.PRIORITY),
    "mind_replay": (replay.TIER, replay.PRIORITY),
    "mind_preoccupation": (preoccupation.TIER, preoccupation.PRIORITY),
}

def _ambient(name, tier):
    if name == "mind_predict":
        return "yes (mark_ambient)"
    return "at the tier call" if tier else "n/a, no tier call"


print()
print("| job | cadence | refractory | phase | cap | knob | default | tier/pri | quiet | ambient |")
print("|---|---|---|---|---|---|---|---|---|---|")
for spec in r.JOB_SPECS:
    faculty = {v: k for k, v in r.JOB_OF.items()}.get(spec.name)
    cadence = (
        f"{spec.every_s} s" if spec.every_s else (spec.cron or "armed (self re-arming)")
    )
    refract, offset = r.PHASES.get(faculty, (None, None))
    knob, default = KNOBS[spec.name]
    tier = TIERS.get(spec.name)
    print(
        f"| `{spec.name}` | {cadence} "
        f"| {'--' if refract is None else f'{refract:.0f} s'} "
        f"| {'--' if offset is None else f'{offset:.0f} s'} "
        f"| {CAPS.get(spec.name, '--')} | `{knob}` | {'on' if default else 'off'} "
        f"| {'--' if tier is None else f'{tier[0]}/{tier[1]}'} "
        f"| {'yes' if spec.quiet else 'no'} "
        f"| {_ambient(spec.name, tier)} |"
    )
print()
print("wall caps: " + ", ".join(f"{s.name} {s.wall_cap_s:g} s" for s in r.JOB_SPECS))
print(f"first fire of the armed jobs: {r.ARMED}")
