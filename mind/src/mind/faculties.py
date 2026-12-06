"""The registry assembly: import every engine, let it register itself.

`mind/nightly.py` is the interface (`Faculty`, `register`, `FACULTIES`); this
module is the one place that knows *which* modules there are. It exists so
four agents can write engines in parallel: a module that has not been written
yet raises `ImportError` here, is logged with its reason, and the window runs
without it.

Every engine module opts in by defining, at module level::

    def register_faculties() -> None:
        register(Faculty(name="rituals", run=_nightly, timeout_s=90.0,
                         deps=("becoming",), order=ORDER["rituals"]))

`register_faculties` is called once per `assemble()`; `register` is idempotent
by name, so calling `assemble()` again (a knob changed, a module was reloaded)
leaves one registry.

Order
-----
`ORDER` is the rules' own sequence, `docs/rules/mind-faculties.md` s1.2 (the
window by clock: opinions 01:45, things 03:05, becoming 03:15, correspond
03:40, rhythm-fold 04:45) refined by s4.4's `RUN_ORDER` for what runs *inside*
becoming's pass -- "lived FIRST (capture Ryan's stated plans before the
reflective passes); interests before goals (goals reads A2); rituals after
relationships (reads C1); episodic LAST so concepts can cluster today's
freshly-admitted moments; self_intentions LAST" (order as of 2026-06-30). In
the pool those stop being children of one script and become peers with
explicit `deps`, which is D1's whole point.

A faculty that registers without an order (the dataclass default, 100) and
whose name is in `ORDER` gets the table's number here, so an engine author
does not have to repeat it.
"""

from __future__ import annotations

import importlib
import logging

from .nightly import FACULTIES, Faculty, register, registry

__all_reexport__ = (Faculty, register)  # engines import these from here or from .nightly

log = logging.getLogger("mind.faculties")

#: The engine modules, in the order they are imported. Membership is the
#: brief's list (task 18 Parts B, C and D); absence is not an error.
ENGINE_MODULES = (
    "becoming",
    #: TASK 324: s12's engine, ORDER 46, between `interests` and `curiosity`.
    #: Imported BEFORE the faculties that read its row is not a requirement --
    #: `deps` orders the run and this tuple only orders the import -- but it is
    #: listed next to `becoming` because its `register_faculties` reads a knob,
    #: and a withheld registration must be visible in the same place as a
    #: missing module.
    "goals",
    #: BRIEF 450: the interest engine, in the reserved ORDER 44. Deterministic,
    #: no model call; `deps` orders the run and this tuple only the import.
    "interests",
    #: TOPIC PAGES (541, topics-design-draft 3.2): the filing leg, ORDER 45,
    #: no model call.
    "pages",
    "rituals",
    "episodic",
    "people",
    #: BRIEF 826: retires the strangers never named, ORDER 51, no model call.
    "people_expiry",
    #: BRIEF 831: deletes the things never seen again, ORDER 53, no model call.
    "objects_expiry",
    "intentions",
    # BRIEF 456: the nightly note, ORDER 70 -- the slot that had no module.
    "correspond",
    #: BRIEF 730 (3): the night's one call for things to come back to, ORDER 75.
    "followups",
    "curiosity",
    #: BRIEF 739: "predict" is retired (no nightly scoring); its module stays
    #: only for its retired row's words.
    "loom",
    "reverie",
    "replay",
    "preoccupation",
    "belief",
    "briefing",
    "music",
    # Task 141 commit 2: the receptivity posteriors, a deterministic fold.
    "receptivity",
    # BRIEF 325: the per-origin motive gains, the second deterministic fold over
    # the same `social.outcome` rows. Listed after `receptivity` because its
    # `deps` names it; the tuple orders the IMPORT and `deps` orders the run.
    "motive_gains",
    # Task 20 Part B.1: rule 160's 04:45 fold and rule 159's mint.
    "rhythm",
    # BRIEF 381: what is usual -- the seen-activity ledger's nightly fold,
    # deterministic, beside rhythm's.
    "seen_activity",
    # BRIEF 702b: the detector's standing set of object names, deterministic.
    "standing_objects",
    # Task 20 Part C: the two weekly jobs.
    "eras",
    "reflect",
    # BRIEF 686: the soul's nightly edit, after everything it reads.
    "selfhood",
)

#: `docs/rules/mind-faculties.md` s1.2 and s4.4. Gaps in the numbering are
#: deliberate: a faculty that arrives later slots between two without a
#: renumbering, and the number is only ever compared, never counted.
ORDER: dict[str, int] = {
    # 01:45 -- deterministic, no model, becoming's dependency.
    "opinions": 10,
    # 03:05 -- object facts, independent of the digest.
    "things": 20,
    #: BRIEF 702b: the standing object names, from perception's day of
    #: evidence; deterministic, depends on nothing the night writes.
    "standing_objects": 21,
    # 03:15 -- the comprehension. Everything below reads its digest.
    "becoming": 30,
    # becoming's RUN_ORDER, as peers with explicit deps.
    "lived": 40,
    "mood_integrate": 42,
    "interests": 44,
    #: Topic pages (541): filing by key, no model call.
    "pages": 45,
    "goals": 46,
    "curiosity": 48,
    "people": 50,
    #: BRIEF 826: the unnamed person rows past the setting are retired.
    "people_expiry": 51,
    #: BRIEF 831: the object rows seen on one day only, past the setting.
    "objects_expiry": 53,
    "rituals": 52,
    "intentions": 54,
    "episodic": 56,
    "concepts": 58,
    "self_intentions": 60,
    #: Topic pages (543, design 3.9 (d)): the card writer, one model call per
    #: due page, after everything it reads and before the nightly note, so no
    #: model call of the design stands in front of goals (46). Registered by
    #: `pages.register_faculties`.
    "page_cards": 62,
    # 03:40 -- the nightly note.
    "correspond": 70,
    #: BRIEF 730 (3): one Tier A call over his turns of the day.
    "followups": 75,
    # The reflective faculties (Part C), after the memory is written. 80 was
    # predict's, retired by brief 739.
    "loom": 82,
    "reverie": 84,
    "replay": 86,
    "preoccupation": 88,
    "belief": 90,
    # Part D: the outside world, last -- reachability, then the summary.
    "briefing": 94,
    "music": 96,
    # Task 141 commit 2: how the robot's acts have landed, per person and kind.
    # Deterministic, reads the social rows, writes into people's own records.
    "receptivity": 97,
    # Task 20 Part B.1: deterministic, depends on nothing the night writes.
    "rhythm_fold": 98,
    # BRIEF 381: the seen-activity fold, rhythm's peer at the same number (ties
    # break on registration order, so it runs after rhythm's). Deterministic,
    # reads only its own day row.
    "seen_activity_fold": 98,
    # BRIEF 325: how the robot's RAISES have landed, per agenda ORIGIN. A new
    # slot AFTER `receptivity`, and 99 rather than something between 97 and 98
    # because there is nothing between them -- the gaps this table promises are
    # elsewhere, and inventing a float here to sit in a gap that does not exist
    # would change what every comparison of this number means. It is therefore
    # after `rhythm_fold` as well, which costs nothing: both are deterministic
    # folds that depend on nothing the night writes, and `deps=("receptivity",)`
    # is what states the one ordering this faculty actually asks for.
    "motive_gains": 99,
    # Task 20 Part C: the weekly pair, Sunday. eras ten minutes ahead of
    # reflect "by schedule only" -- the job table names no dependency.
    "eras": 118,
    "reflect": 120,
}


def assemble(*, modules: tuple[str, ...] = ENGINE_MODULES) -> list[Faculty]:
    """Import each engine, call its `register_faculties()`, return the registry.

    Never raises for a module that is missing or broken: the window is worth
    more than any one faculty, and the reason is logged and returned by
    `skipped()` so `/health.nightly` can show it.
    """
    _SKIPPED.clear()
    for name in modules:
        try:
            module = importlib.import_module(f".{name}", __package__)
        except ImportError as exc:
            _SKIPPED[name] = f"not importable: {exc}"
            log.info("nightly: faculty module %s skipped (%s)", name, exc)
            continue
        except Exception as exc:  # noqa: BLE001 - a half-written module is not
            # an ImportError (a SyntaxError, a bad constant at import time), and
            # the window is worth more than any one faculty. Four sessions write
            # these modules in parallel; one of them mid-save must not take the
            # night down.
            _SKIPPED[name] = f"import failed: {type(exc).__name__}: {exc}"
            log.warning("nightly: faculty module %s failed to import: %s", name, exc)
            continue
        hook = getattr(module, "register_faculties", None)
        if hook is None:
            _SKIPPED[name] = "no register_faculties()"
            log.info("nightly: faculty module %s has no register_faculties()", name)
            continue
        try:
            hook()
        except Exception as exc:  # noqa: BLE001 - one engine never kills the night
            _SKIPPED[name] = f"register_faculties() failed: {exc}"
            log.warning("nightly: %s.register_faculties() failed: %s", name, exc)
    _apply_order()
    return registry()


_SKIPPED: dict[str, str] = {}


def skipped() -> dict[str, str]:
    """`{module: reason}` for every engine the last `assemble()` left out."""
    return dict(_SKIPPED)


def _apply_order() -> None:
    """Fill in the table's number for a faculty that registered without one."""
    from dataclasses import replace

    default = Faculty.__dataclass_fields__["order"].default
    for i, f in enumerate(FACULTIES):
        if f.order == default and f.name in ORDER:
            FACULTIES[i] = replace(f, order=ORDER[f.name])


__all__ = ["ENGINE_MODULES", "ORDER", "assemble", "skipped"]
