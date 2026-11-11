#!/usr/bin/env python3
"""`refs/push-take/`: the three forms, their liveness, and the only reader.

Brief 312's amendment (2026-10-30), item (d). **THE REF SET IS THE ONLY SHARED
STATE THE TWO BOXES HAVE** -- neither can see the other's hold record, its
process table or its session -- and until today three files each parsed that
set by hand: `push_gate.sh` with four `case` arms and a glob, `arm_watcher.sh`
with a fifth arm over the carrier file, and every reader at a terminal with
`git ls-remote | grep`. Four of the seven stalls of 2026-10-30 were a reader
applying the wrong one of those parsers' ideas of "live".

THE THREE FORMS, enumerated here and nowhere else:

    refs/push-take/<box>-<due>                 PUSH    a push's own lock
    refs/push-take/receipt-<box>-<due>         WINDOW  a receipt is RUNNING
    refs/push-take/receipt-done-<box>-<due>    DONE    a receipt FINISHED

**AND THE RULE THAT WAS WRONG: LIVENESS IS THE DUE TIME, NEVER THE PREFIX.**

gx10-1's framing, which is the whole repair: a push yields to a receipted push
BECAUSE the receipted one cannot be retaken for nothing and a docs push can.
That is sound about a LIVE window. It was never sound about a FINISHED one --
a finished receipt cannot be retaken either, because there is nothing left to
take. The gate was applying a rule about cost to an object that no longer had
that cost, and it cost four stalls in one night:

  * a spent `receipt-done-gx10-1-*` refused gx10-2's live push, whose holder
    had already said in writing it was not pushing (released by hand);
  * the mirror, `receipt-done-gx10-2-*` against gx10-1 (released by hand);
  * GREEN AGAINST GREEN: both boxes finished at once, each done-ref read to
    the other's gate as a live hold, and neither pushed in the order its own
    ref implied.

So a DONE ref is SPENT: never a hold, at any time, not even before its due --
there is no instant at which a finished receipt costs anything to retake. The
reader sweeps it, because a marker that holds nothing and looks like a hold is
worse than no marker at all.

A WINDOW is live until **its due plus fifteen minutes**, which is the
inter-box rule's own number ("until done or T plus 15 minutes, whichever
first") and is now the SAME number the local `push-hold` record is void past,
so the two carriers of one window cannot disagree about when it ends.

A PUSH lock is **unchanged**, deliberately. On 2026-10-30 a bare lock looked
stale twice and was legitimately held both times; the discriminator was the
PROCESS, not origin's head. It worked, so it gets no grace and no new state.

WHAT THIS DOES NOT FIX, said here rather than left for a reader to discover:
nothing below lets either box see the other's state. It makes the one shared
set READABLE -- one parser, three named forms, a liveness anyone can re-derive
-- and it stops the set lying about what is held. It does not give the boxes a
channel. Every one of the seven stalls was ultimately resolved by a message,
and that is still true after this file exists.

BRIEF 337 (2026-10-30) ADDS TWO VERBS AND CHANGES NO EXISTING ONE.

`holders` answers a SECOND question about the same set -- "what does this ref
mean to a LAND that is about to push" -- and it is a second NAMED question in
the one parser rather than a second parser. The yield rule it serves is
PRESENCE and nothing else: a peer ref present means wait, absent means land,
and there is NO ancestry test. An earlier form of 337 compared a done ref's
target to `origin/main`; that reading is deleted, because `--push-docs-union`
composes a NEW commit over the peer's docs (measured 2026-10-30: gx10-1's
done-ref pointed at d573a623 with tree d0c1b7da and what landed was 295a868c
with tree f0418853), so an ancestry test reads "unlanded for ever" after any
union push. **`holders` THEREFORE PRINTS NO SHA**: a reader that cannot name an
object cannot resolve one, and `ls-remote` is the whole read.

Its verdicts differ from `state_of`'s on ONE form, deliberately: a peer
`receipt-done-*` INSIDE its due is a HOLD to a land (a green that has not
pushed yet), and past its due it is ABANDONED -- permissive, named out loud,
and nothing has to clear it by hand because the expiry is in its name. That
does not reopen the stalls 312 closed, because the publishing push now swaps
the done ref for its push lock in ONE ref update (`swap`), so a done ref still
at origin means a green whose push has NOT BEGUN, and there is no instant in
which an unlanded green has neither marker.

`swap` is that one ref update: release this ref and take that one, atomically.

USAGE
    tools/push_take.py forms
    tools/push_take.py classify <ref> [--now EPOCH]
    tools/push_take.py read    [--repo DIR] [--remote NAME] [--now EPOCH]
    tools/push_take.py holders --box BOX [--repo DIR] [--remote NAME] [--now EPOCH]
    tools/push_take.py name    --form window|done|push --box BOX --due EPOCH
    tools/push_take.py take    --form window|push --box BOX --due EPOCH --sha SHA
    tools/push_take.py swap    <ref-to-release> --form push --box BOX --due EPOCH --sha SHA
    tools/push_take.py release <ref> [--repo DIR] [--remote NAME]

`read` prints one line per ref at the remote, five fields:

    <STATE> <FORM> <ref> <due> <sha>

which is the shape `push_gate.sh`'s readers already parse. STATE is LIVE,
SPENT, DEAD or UNREADABLE and **only LIVE is a hold**; everything else is
sweepable. `classify` prints `<STATE> <FORM> <box> <due> <ref>` and exits 0 on
LIVE, 1 otherwise, 2 on a ref outside the namespace -- a status a shell can
branch on without parsing.

BRIEF 432 (3): `read` and `holders` exit **93** with one stderr line naming
the remote and git's first error line, and print nothing, when `ls-remote`
exits non-zero. An unread remote is never an empty listing.

`holders` prints one line per ref at the remote, SIX fields and no sha:

    <VERDICT> <FORM> <box> <due> <until> <ref>

VERDICT is HOLD, ABANDONED, DEAD, MINE or UNREADABLE and **only HOLD is a
wait**; `until` is the instant that hold ends (a window's due plus its grace,
a done ref's or a lock's own due), which is what a caller adds its margin to.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

NAMESPACE = "refs/push-take"

#: The grace a WINDOW keeps past its due. The inter-box rule's own number, and
#: the same constant `push_gate.sh` voids the local hold record past, because a
#: window described by two carriers that disagree is stall 7's shape.
WINDOW_GRACE_S = 900

#: `(form, infix)`, **DONE FIRST**, and the order is load-bearing rather than
#: tidy: `receipt-done-boxA-1` also starts with `receipt-`, so a table tried in
#: the other order labels every finished receipt a running one -- which is the
#: glob-order fault `push_gate.sh` carries three comments about, now in one
#: table instead of five `case` statements.
FORMS: tuple[tuple[str, str], ...] = (
    ("DONE", "receipt-done-"),
    ("WINDOW", "receipt-"),
    ("PUSH", ""),
)

STATES = ("LIVE", "SPENT", "DEAD", "UNREADABLE")


class NotATake(ValueError):
    """A ref outside `refs/push-take/`. NEVER guessed at, never defaulted.

    `except NotATake` is a decision; a `form == "PUSH"` fallback over an
    unparsed name would be an accident, and the accident would delete refs.
    """


def parse_due(tail: str) -> int | None:
    """The due epoch out of a name's trailing segment, or None.

    **BOTH SPELLINGS, because the amendment names both** ("its blob or its
    name carrying `due=<epoch>`") and every ref written before today carries
    the bare number. A tail that parses as neither is None and is reported as
    UNREADABLE -- never as 0, which would read as "due in 1970" and sweep a
    live hold.
    """
    if tail.startswith("due="):
        tail = tail[len("due="):]
    if tail.isdigit():
        return int(tail)
    return None


def parse(ref: str) -> tuple[str, str, int | None]:
    """`(form, box, due)` from a ref name. Raises `NotATake` outside the set."""
    if not ref.startswith(NAMESPACE + "/"):
        raise NotATake(f"not in {NAMESPACE}/: {ref}")
    rest = ref[len(NAMESPACE) + 1:]
    form = "PUSH"
    for name, infix in FORMS:
        if infix and rest.startswith(infix):
            form, rest = name, rest[len(infix):]
            break
    #: **THE DUE COMES OFF THE TAIL AND THE BOX IS WHAT IS LEFT, because a box
    #: name CONTAINS A DASH.** `gx10-1` comes back as `gx10` from any split
    #: that reads left to right, and a verdict would then be filed under a box
    #: that does not exist (280 step 2 found this in the shell version).
    box, _, tail = rest.rpartition("-")
    if not box:
        box, tail = rest, ""
    return form, box, parse_due(tail)


def state_of(form: str, due: int | None, now: int) -> str:
    """The one place "is this a hold" is answered. Only LIVE is a hold."""
    if form == "DONE":
        #: SPENT BEFORE ITS DUE AS WELL AS AFTER, and that is the amendment
        #: rather than an edge case: there is no instant at which a finished
        #: receipt costs anything to retake, so there is no instant at which
        #: the yield rule applies to it.
        return "SPENT"
    if due is None:
        #: Not a hold and NOT swept either: a name nobody can date is a name
        #: nobody should delete on a guess. It is reported, loudly, which is
        #: what the old shell parser's silent `continue` never did.
        return "UNREADABLE"
    if form == "WINDOW":
        return "LIVE" if now < due + WINDOW_GRACE_S else "DEAD"
    return "LIVE" if now < due else "DEAD"


def holder_verdict(form: str, box: str, due: int | None, now: int,
                   me: str) -> tuple[str, int | None]:
    """337: what this ref means to a LAND about to push. `(verdict, until)`.

    **A SECOND NAMED QUESTION, NOT A SECOND PARSER.** `state_of` answers "is
    this a hold against a PUSH ROUTE" and is unchanged, because gx10-1's
    agents branch on what it produces (exit 14 and the sweep). This answers
    "must a LAND wait", and it differs on exactly one form:

      * MINE first, and before the due is even read: the box's own ref holds
        nothing against the box's own land (the brief's own case list), and a
        ref of mine whose tail does not parse is still mine.
      * A peer `receipt-done-*` INSIDE its due is a HOLD. Under 312 it was
        SPENT at every instant, which was right while a done ref could outlive
        the push it was taken for; `swap` ends that -- the publishing push
        releases the done ref and takes its lock in one ref update -- so a
        done ref at origin now means a green whose push HAS NOT BEGUN.
      * Past its due it is ABANDONED: permissive, and the caller says so out
        loud naming the ref. Nothing clears it by hand; the expiry is in the
        name and this reads it.

    A WINDOW keeps its 900 s grace and a PUSH lock gets none, both exactly as
    `state_of` has them, because those two were never the thing that was wrong
    (stall 4 was a lock that worked).
    """
    if box == me:
        return "MINE", due
    if due is None:
        return "UNREADABLE", None
    if form == "WINDOW":
        until = due + WINDOW_GRACE_S
        return ("HOLD" if now < until else "DEAD"), until
    if form == "DONE":
        return ("HOLD" if now < due else "ABANDONED"), due
    return ("HOLD" if now < due else "DEAD"), due


def name_for(form: str, box: str, due: int) -> str:
    infix = dict((f, i) for f, i in FORMS)[form]
    return f"{NAMESPACE}/{infix}{box}-{due}"


#: Brief 432 (3): the exit `read` and `holders` refuse with when the remote
#: could not be read. Distinct from 1 (a git write failed) and 2 (a usage or
#: namespace refusal), so a shell caller can tell "unread" from "empty".
REMOTE_UNREAD_EXIT = 93


class RemoteUnread(RuntimeError):
    """`git ls-remote` exited non-zero: the remote was NOT read (432 (3)).

    One line, naming the remote and the error's first line. Never an empty
    listing: an unreachable origin read as "no refs" is a push let through a
    window.
    """

    exit_code = REMOTE_UNREAD_EXIT


def ls_remote(repo: Path, remote: str) -> list[tuple[str, str]]:
    out = subprocess.run(["git", "-C", str(repo), "ls-remote", remote,
                          f"{NAMESPACE}/*"], capture_output=True, text=True)
    if out.returncode != 0:
        first = next((ln.strip() for ln in out.stderr.splitlines() if ln.strip()),
                     "no error text")
        raise RemoteUnread(f"push_take: {remote} was not read "
                           f"(git ls-remote exit {out.returncode}): {first}")
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            rows.append((parts[0], parts[1]))
    return rows


def _now(args: argparse.Namespace) -> int:
    import time

    return args.now if args.now is not None else int(time.time())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=("forms", "classify", "read", "holders",
                                     "name", "take", "swap", "release"))
    ap.add_argument("ref", nargs="?", default=None)
    ap.add_argument("--now", type=int, default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--form", default=None,
                    choices=("window", "done", "push"))
    ap.add_argument("--box", default=None)
    ap.add_argument("--due", type=int, default=None)
    ap.add_argument("--sha", default=None)
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else Path.cwd()
    try:
        return _verb(args, repo)
    except RemoteUnread as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code


def _verb(args: argparse.Namespace, repo: Path) -> int:
    if args.verb == "forms":
        for form, infix in FORMS:
            print(f"{form} {NAMESPACE}/{infix}<box>-<due>")
        print(f"grace WINDOW {WINDOW_GRACE_S}s past its due; PUSH none; "
              f"DONE is SPENT and is never a hold")
        return 0

    if args.verb == "name":
        if not (args.form and args.box and args.due is not None):
            print("name wants --form, --box and --due", file=sys.stderr)
            return 2
        print(name_for(args.form.upper(), args.box, args.due))
        return 0

    if args.verb == "classify":
        if not args.ref:
            print("classify wants a ref", file=sys.stderr)
            return 2
        try:
            form, box, due = parse(args.ref)
        except NotATake as exc:
            print(str(exc), file=sys.stderr)
            return 2
        state = state_of(form, due, _now(args))
        print(f"{state} {form} {box} {due if due is not None else 'none'} {args.ref}")
        return 0 if state == "LIVE" else 1

    if args.verb == "read":
        now = _now(args)
        for sha, ref in ls_remote(repo, args.remote):
            try:
                form, _box, due = parse(ref)
            except NotATake:
                continue
            state = state_of(form, due, now)
            print(f"{state} {form} {ref} {due if due is not None else 'none'} {sha}")
        return 0

    if args.verb == "holders":
        if not args.box:
            print("holders wants --box (the box asking; its own refs are MINE)",
                  file=sys.stderr)
            return 2
        now = _now(args)
        #: SORTED BY THE REF NAME so two reads of one remote print in one
        #: order: a caller that picks "the hold that ends last" sorts by
        #: `until` itself, and a caller comparing two listings must not be
        #: reading `ls-remote`'s order.
        for _sha, ref in sorted(ls_remote(repo, args.remote), key=lambda r: r[1]):
            try:
                form, box, due = parse(ref)
            except NotATake:
                continue
            verdict, until = holder_verdict(form, box, due, now, args.box)
            print(f"{verdict} {form} {box} "
                  f"{due if due is not None else 'none'} "
                  f"{until if until is not None else 'none'} {ref}")
        return 0

    if args.verb == "take":
        if not (args.form and args.box and args.due is not None and args.sha):
            print("take wants --form, --box, --due and --sha", file=sys.stderr)
            return 2
        ref = name_for(args.form.upper(), args.box, args.due)
        got = subprocess.run(["git", "-C", str(repo), "push", "--quiet",
                              args.remote, f"{args.sha}:{ref}"],
                             capture_output=True, text=True)
        if got.returncode != 0:
            print(got.stderr.strip(), file=sys.stderr)
            return 1
        print(ref)
        return 0

    if args.verb == "swap":
        #: **337: THE PUBLISHING PUSH RELEASES ITS DONE REF AND TAKES ITS PUSH
        #: LOCK IN ONE REF UPDATE.** Two pushes leave a hole between them, and
        #: the hole was measured: 2026-10-30 22:01:08Z, an empty namespace read
        #: while gx10-1's push was 17 seconds into flight. Presence can only be
        #: the whole condition if there is no instant at which an unlanded green
        #: has neither marker.
        #:
        #: **AND IT IS THE `:ref` DELETION FORM, NOT `--delete`**, which is a
        #: measured refusal and not a style: `git push --atomic origin --delete
        #: <a> <b>:<c>` dies at `fatal: --delete only accepts plain target ref
        #: names`, because `--delete` applies to every refspec in the call. One
        #: transaction, both updates, or neither.
        if not (args.ref and args.form and args.box and args.due is not None
                and args.sha):
            print("swap wants a ref to release and --form, --box, --due, --sha",
                  file=sys.stderr)
            return 2
        try:
            parse(args.ref)
        except NotATake as exc:
            print(str(exc), file=sys.stderr)
            return 2
        new = name_for(args.form.upper(), args.box, args.due)
        got = subprocess.run(["git", "-C", str(repo), "push", "--atomic",
                              "--quiet", args.remote,
                              f":{args.ref}", f"{args.sha}:{new}"],
                             capture_output=True, text=True)
        if got.returncode != 0:
            print(got.stderr.strip(), file=sys.stderr)
            return 1
        print(new)
        return 0

    #: release
    if not args.ref:
        print("release wants a ref", file=sys.stderr)
        return 2
    try:
        parse(args.ref)
    except NotATake as exc:
        print(str(exc), file=sys.stderr)
        return 2
    got = subprocess.run(["git", "-C", str(repo), "push", "--quiet",
                          args.remote, "--delete", args.ref],
                         capture_output=True, text=True)
    if got.returncode != 0:
        print(got.stderr.strip(), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
