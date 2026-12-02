"""BRIEF 702e: a name joins another by what the words mean, never by where
the boxes are.

702b joined two listed names when the detector "flipped" between them on one
box (`_count_flips`, cumulative from boot, `_join_flips` at 3) and applied
every pending standing-standing pair at the nightly unconditionally. Live, it
made "microphone arm" an alias of "model rocket". Ryan: "objects are often
placed in front of or beside eachother and moved around". So:

* GEOMETRY NEVER JOINS NAMES: no overlap, in one tick or across ticks;
* a vocabulary-wide alias is a fact about WORDS: near-text 0.95 as before,
  and a near-but-below pair is put to ONE Tier B judgement, cached per
  unordered pair and never asked twice;
* the detector and the look disagreeing at a place is about that ONE thing:
  the look's name becomes its label, the detector's its former name, and no
  alias is made;
* the nightly joins nothing by itself;
* `unjoin` restores both names.

Each test was run on origin/main 589eeb518 (the pre-702e tree) and failed
there; the DONE lists how.
"""

from __future__ import annotations

import json
import math

from perception import detect_objects as do
from perception import objects as obj
from perception import vocabulary as voc


class _Clock:
    def __init__(self, wall: float = 1_800_000_000.0):
        self.t = wall

    def __call__(self) -> float:
        return self.t


def _sims(table: dict[frozenset, float]):
    def similar(a, b):
        return 1.0 if a == b else table.get(frozenset({a, b}), 0.1)
    return similar


def _book(seed, sims=None, clock=None):
    return voc.TierBook(seed, wall=clock or _Clock(), similar=_sims(sims or {}))


def _box(name: str, x: float, w: float = 100.0, y: float = 100.0, h: float = 100.0):
    return do.ObjectDetection(bbox=(x, y, x + w, y + h), score=0.9,
                              label=do.normalise(name), raw_label=name)


def _no_join(book) -> None:
    assert book.aliases == voc.FIXED_ALIASES
    assert getattr(book, "pending", []) == []
    assert [j for j in getattr(book, "joins", []) if j.get("state") == "applied"] == []
    assert set(book.listed()) >= {"cup", "bottle"}


# ---------------------------------------------------------------- geometry


def test_a_cup_beside_in_front_of_or_on_top_of_a_bottle_joins_nothing():
    """Beside (IoU ~0.33 in the same tick), in front of (IoU ~0.67), and on top
    of (the bottle hidden on alternate ticks, the cup at its place): for any
    number of ticks, nothing is joined. RED on 589eeb518: the alternating
    case counted 'flips' and held the pair for the nightly."""
    for arrange in ("beside", "in front", "on top"):
        clock = _Clock()
        book = _book(("cup", "bottle"), clock=clock)
        for i in range(60):
            if arrange == "beside":
                dets = [_box("bottle", 300.0), _box("cup", 350.0)]
            elif arrange == "in front":
                dets = [_box("bottle", 300.0), _box("cup", 320.0)]
            else:
                dets = [_box("cup", 300.0)] if i % 2 else [_box("bottle", 302.0)]
            book.observe(dets, book.listed())
            book.step()
            clock.t += 1.0
        _no_join(book)


def test_a_thing_moved_across_the_desk_joins_nothing():
    """A cup carried back and forth over the place a bottle stands, hiding it
    as it passes. RED on 589eeb518: the hidden bottle's box, best-matched to
    the cup's on the next tick, counted as flips until the pair was held."""
    clock = _Clock()
    book = _book(("cup", "bottle"), clock=clock)
    xs = [100.0 + 20.0 * k for k in range(31)]
    for sweep in range(6):
        for x in (xs if sweep % 2 == 0 else xs[::-1]):
            hidden = abs(x - 400.0) < 30.0
            dets = [_box("cup", x)] + ([] if hidden else [_box("bottle", 400.0)])
            book.observe(dets, book.listed())
            book.step()
            clock.t += 1.0
    _no_join(book)


# ---------------------------------------------------------------- words


class _Client:
    """Tier B's `complete(messages)`, as `gist.TierBClient` answers it: one
    reply for every call, or the replies in turn (BRIEF 702f: each pair is two
    calls, one per direction of "is every A a kind of B?")."""

    def __init__(self, reply):
        self.replies = [reply] if isinstance(reply, str) else list(reply)
        self.calls: list[list[dict]] = []

    def complete(self, messages):
        self.calls.append(messages)
        reply = self.replies[min(len(self.calls), len(self.replies)) - 1]
        return reply, {}, "stop"


class _Store:
    def __init__(self):
        self.rows: dict = {}

    def get(self, table, key):
        return self.rows.get((table, key))

    def set(self, table, key, value, *, writer: str):
        self.rows[(table, key)] = value

    def query(self, *a, **k):
        return []


class _Cache:
    def missing(self, names):
        return []

    def __len__(self):
        return 0


def _judged_book(seed, proposed, cos, reply):
    pair = frozenset({seed[0], proposed})
    clock = _Clock()
    book = _book(seed, sims={pair: cos}, clock=clock)
    client = _Client(reply)
    worker = voc.VocabularyWorker(_Store(), _Cache(), judge=voc.NameJudge(client))
    book.can_judge = True
    book.propose([proposed])
    for _ in range(6):      # BRIEF 702f: a group's own verdict takes two more
        voc.exchange(book, worker)
        book.step()
        worker.pump()
        clock.t += 1.0
    return book, worker, client


def test_a_near_name_below_the_text_bar_is_joined_after_one_judgement():
    """`computer monitor` proposed with `monitor` listed, their cosine in the
    judging band (the encoder's real figure for this pair is 0.9618, already
    a near-text join; the band is exercised with 0.90): ONE Tier B
    judgement, the more specific name joined under the general, and the
    judgement never asked again -- not on the next steps, not after a restart
    from the row. RED on 589eeb518: no judgement exists; the name went to
    trial. CHANGED BY BRIEF 702f: the judgement is "is every A a kind of B?"
    asked both ways (two calls), and since "monitor" is a fixed alias of
    "screen", the join is to the group's head, "screen", which needs its own
    verdict (two more calls): a group is one level deep. CHANGED BY 702f
    revision: only a MUTUAL verdict joins (a kind is a relation), and the
    newcomer must be the same name as every member: screen, laptop and
    monitor (six calls in all, every answer YES)."""
    book, worker, client = _judged_book(("monitor",), "computer monitor", 0.90, "YES")
    assert len(client.calls) == 6
    assert book.aliases.get("computer monitor") == "screen"
    assert book.resolve("computer monitor") == book.resolve("monitor") == "screen"
    assert "computer monitor" not in book.listed()
    (join,) = [j for j in book.joins if j["alias"] == "computer monitor"]
    assert join["rule"] == "mutual" and join["keep"] == "screen"
    assert join["asked_keep"] == "monitor"
    assert join["cos"] == 0.9 and join["judgement"]["verdict"] == "mutual"
    # The call saw the two names' text and nothing else.
    text = json.dumps(client.calls[0])
    assert "computer monitor" in text and "monitor" in text and "image" not in text
    # Never asked twice, across a restart.
    row = json.loads(json.dumps(book.snapshot()))
    again = _book(("monitor",), sims={frozenset({"monitor", "computer monitor"}): 0.9})
    again.restore(row)
    again.can_judge = True
    again.unjoin("computer monitor")
    again.propose(["computer monitor"])
    again.step()
    assert again.to_judge() == []


def test_two_names_judged_different_are_never_joined():
    """`chair` and `bowl`, in the band: judged different, never joined, and the
    proposed name goes to its trial. RED on 589eeb518: no judgement exists.
    (BRIEF 702f: NO both ways, two calls.)"""
    book, worker, client = _judged_book(("chair",), "bowl", 0.82, "NO")
    assert len(client.calls) == 2
    assert book.aliases == voc.FIXED_ALIASES
    assert "bowl" in book.tier("trial")
    (v,) = book.judgements.values()
    assert v["verdict"] == "different"


def test_a_reply_outside_the_three_words_is_refused_at_the_boundary():
    judge = voc.NameJudge(_Client("Yes, I think they are the same."))
    try:
        judge.ask("chair", "bowl")
    except ValueError:
        pass
    else:
        raise AssertionError("a free-text reply was accepted")


def test_below_the_judging_bar_nothing_is_asked():
    book, worker, client = _judged_book(("cup",), "bottle", voc.JUDGE_COS - 0.01, "FIRST")
    assert client.calls == [] and book.aliases == voc.FIXED_ALIASES


# ---------------------------------------------------------------- one thing

W, H = 1920, 1080
F = (W / 2.0) / math.tan(math.radians(49.0))


def _det(name: str, bearing_deg: float, width_deg: float = 4.0) -> do.ObjectDetection:
    def x(deg: float) -> float:
        return W / 2.0 + F * math.tan(math.radians(deg))

    lo, hi = x(bearing_deg - width_deg / 2.0), x(bearing_deg + width_deg / 2.0)
    return do.ObjectDetection(bbox=(lo, 400.0, hi, 600.0), score=0.9,
                              label=do.normalise(name), raw_label=name)


def test_the_look_s_name_renames_that_one_thing_and_makes_no_alias():
    """The detector has called a thing 'model rocket' for a long while; the
    detector also finds 'microphone arm' at that place, and the look keeps
    saying 'microphone arm'. That thing is renamed 'microphone arm', 'model
    rocket' is its former name (also called), and the vocabulary gains no
    alias ('model rocket' stays a listable name). RED on 589eeb518: 'model
    rocket' out-counted it, so the thing kept the wrong name. CHANGED BY
    BRIEF 702f (4): the look's WEIGHT renames it (two namings pass the
    detector's label, which the look never gave, by the margin), not the
    look's last word."""
    clock = _Clock()
    book = _book(("model rocket", "lamp"), clock=clock)
    model = obj.ObjectModel()
    model.wall = clock
    model.resolve_label = lambda label: voc.label_of(book.resolve(label.replace("_", " ")))
    for t in range(30):
        model.sight([_det("model rocket", 10.0)], float(t), (W, H))
    model.sight([_det("microphone arm", 10.0)], 30.0, (W, H))
    for _ in range(2):
        clock.t += 60.0
        book.propose(["microphone arm", "lamp"])
        model.look([book.label(n) for n in ("microphone arm", "lamp")])
    (thing,) = model.entities.values()
    assert thing.label == "microphone_arm"
    assert thing.names["model_rocket"] == 30
    assert thing.also_called == ["model_rocket"]
    assert model.rename_events[-1]["why"] == "look"
    assert book.aliases == voc.FIXED_ALIASES
    assert "model rocket" in book.listed()


def test_a_detector_name_never_out_counts_the_look_s():
    """Once the look's name holds the thing, the detector's old habit does not
    take it back by count."""
    clock = _Clock()
    model = obj.ObjectModel()
    model.wall = clock
    for t in range(5):
        model.sight([_det("model rocket", 10.0)], float(t), (W, H))
    model.sight([_det("microphone arm", 10.0)], 6.0, (W, H))
    model.look(["microphone_arm"])
    clock.t += 60.0
    model.look(["microphone_arm"])
    for t in range(7, 20):
        model.sight([_det("model rocket", 10.0)], float(t), (W, H))
    (thing,) = model.entities.values()
    assert thing.label == "microphone_arm"


# ---------------------------------------------------------------- the nightly


def test_the_nightly_joins_nothing_by_itself():
    """RED on 589eeb518: a pending pair dropped 'toy plane' from the set and
    the rebuild handed the book a join to apply unconditionally."""
    from mind import standing_objects as so

    out = so.rebuild({
        "tiers": {"standing": {"rocket": {}, "toy plane": {}}},
        "day": {"rocket": {"hours": 9}, "toy plane": {"hours": 9}},
        "pending_joins": [["rocket", "toy plane"]]})
    assert set(out["names"]) == {"rocket", "toy plane"}
    assert out["joins"] == []
    book = _book(("rocket", "toy plane"))
    book.apply_standing(out["names"], built="night")
    assert book.aliases == voc.FIXED_ALIASES
    assert set(book.tier("standing")) == {"rocket", "toy plane"}
    assert book.snapshot().get("pending_joins", []) == []


# ---------------------------------------------------------------- unjoin


def test_unjoin_restores_both_names():
    """A near-text join undone: both names are their own again, the alias is
    a candidate the look's next naming tries, the record says so, and the pair
    is not joined again by the same rule. RED on 589eeb518: no unjoin."""
    clock = _Clock()
    book = _book(("shelf",), sims={frozenset({"shelf", "shelve"}): 0.9876}, clock=clock)
    book.propose(["shelve"])
    book.step()
    assert book.resolve("shelve") == "shelf"
    (join,) = book.joins
    assert join["rule"] == "near_text" and join["cos"] == 0.9876
    clock.t += 5.0
    assert book.unjoin("shelve") is True
    assert book.resolve("shelve") == "shelve" and "shelve" not in book.aliases
    assert "shelve" not in book.records["shelf"].aliases
    assert book.records["shelf"].tier == "standing"
    assert join["state"] == "unjoined"
    book.propose(["shelve"])
    book.step()
    assert book.resolve("shelve") == "shelve"
    assert "shelve" in book.tier("trial")
    assert book.unjoin("laptop") is False       # a fixed alias is not unjoined


# ------------------------------------------- two different things, together
# incidents.md: anything that decides two observations are one thing is tested
# with two DIFFERENT things seen together. One test per path this landing keeps
# or adds: the near-text join, the judged join, and the per-thing rename.


def test_a_cup_in_front_of_a_bottle_is_two_things_and_neither_is_renamed():
    """The per-thing path. A cup in front of a bottle on every frame (their
    boxes overlap at IoU ~0.76), the look having named the cup more lately:
    two things, each its own name, no rename. RED on 589eeb518: the cup's box
    landed on the bottle's thing (a same-frame 'twin' at IoU >= 0.5)."""
    clock = _Clock()
    book = _book(("cup", "bottle"), clock=clock)
    book.propose(["bottle"])
    clock.t += 30.0
    book.propose(["cup"])
    model = obj.ObjectModel()
    model.wall = clock
    for t in range(30):
        model.sight([_det("cup", 10.5, width_deg=3.5), _det("bottle", 10.0)],
                    float(t), (W, H))
        if t % 5 == 4:      # BRIEF 702f: the look keeps naming the cup
            clock.t += 60.0
            model.look(["cup"])
    for t in range(30, 60):
        model.sight([_det("bottle", 10.0), _det("cup", 10.5, width_deg=3.5)],
                    float(t), (W, H))
        if t % 5 == 4:
            clock.t += 60.0
            model.look(["cup"])
    assert sorted(e.label for e in model.entities.values()) == ["bottle", "cup"]
    assert model.renames == 0 and model.same_frame_votes == 0
    assert book.aliases == voc.FIXED_ALIASES


def test_a_cup_beside_a_bottle_both_named_by_the_look_renames_neither():
    clock = _Clock()
    book = _book(("cup", "bottle"), clock=clock)
    book.propose(["cup", "bottle"])
    model = obj.ObjectModel()
    model.wall = clock
    for t in range(30):
        model.sight([_det("bottle", 10.0), _det("cup", 14.0)], float(t), (W, H))
        if t % 5 == 4:
            model.look([book.label(n) for n in ("bottle", "cup")])
    assert sorted(e.label for e in model.entities.values()) == ["bottle", "cup"]
    assert model.renames == 0


def test_cup_and_bottle_judged_different_and_seen_together_are_never_joined():
    """The judged path: in the band, judged different, then seen together
    tick after tick, overlapping: never joined, never asked again."""
    book, worker, client = _judged_book(("bottle",), "cup", 0.83, "NO")
    for _ in range(30):
        book.observe([_box("bottle", 300.0), _box("cup", 320.0)], book.listed())
        voc.exchange(book, worker)
        book.step()
        worker.pump()
    assert len(client.calls) == 2
    assert book.aliases == voc.FIXED_ALIASES and book.joins == []
    assert {"cup", "bottle"} <= set(book.listed())


def test_two_names_just_under_the_text_bar_seen_together_are_not_joined_by_text():
    """The near-text path: dvd/cd at 0.945 (702b's measured pair of two
    things), seen together; with no judge wired, nothing joins them."""
    book = _book(("cd",), sims={frozenset({"cd", "dvd"}): 0.9448})
    book.propose(["dvd"])
    for _ in range(10):
        book.step()
        book.observe([_box("cd", 300.0), _box("dvd", 310.0)], book.listed())
    assert book.aliases == voc.FIXED_ALIASES and book.joins == []
    assert {"cd", "dvd"} <= set(book.listed())
