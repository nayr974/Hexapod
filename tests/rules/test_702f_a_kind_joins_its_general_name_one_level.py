"""BRIEF 702f: a name joins only the general name it is a kind of, one level
deep; the fixed aliases are fixed; the look renames a thing by its weight.

The first live hour after 702e (2026-12-01 22:04:48-23:04:48Z) chained
pairwise "same" verdicts (vinyl record -> record player -> record -> records
-> record collection although record collection / record player was judged
DIFFERENT), overrode the fixed aliases (monitor -> monitor arm, water bottle
-> thermos, screen -> computer monitor), joined parts to wholes (microphone /
microphone arm, lamp shade / desk lamp) and renamed things 365 times on the
look's last word. Planning: "The judge is sound pair by pair; what is wrong is
the question it is asked and how verdicts are applied, and the look's renames
flap."

TIER B IS A STUB HERE (`_KindClient`), answering each question from a table.
Under 702e's question ("same kind of thing? FIRST/SECOND/DIFFERENT") it gives
the answers the live Tier B gave in that hour (`state.perception.objects.
vocabulary.judgements`); under 702f's ("is every A a kind of B?") it gives the
table's truth. The cosines are the live row's. Whether the real Tier B answers
the new question as the table does is the replay's to show
(`tools/replay_joins_702f.py`), not these tests'.

Each test was run on 6baccfe12's code (702e) and failed there except the
unjoin test, which is a keep-as-before guard and passed on both.
"""

from __future__ import annotations

import json
import math
import re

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


#: The live row's cosines (`judgements[*].cos`, 2026-12-01).
LIVE_COS = {
    frozenset({"vinyl record", "record player"}): 0.8942,
    frozenset({"record", "record player"}): 0.9019,
    frozenset({"record", "vinyl record"}): 0.9259,
    frozenset({"record", "records"}): 0.9291,
    frozenset({"records", "vinyl record"}): 0.888,
    frozenset({"record player", "records"}): 0.8366,
    frozenset({"records", "record collection"}): 0.916,
    frozenset({"record collection", "vinyl record"}): 0.8657,
    frozenset({"record", "record collection"}): 0.8749,
    frozenset({"record collection", "record player"}): 0.8544,
    frozenset({"microphone", "microphone arm"}): 0.8583,
    frozenset({"lamp shade", "desk lamp"}): 0.8942,
    frozenset({"television", "computer monitor"}): 0.8692,
    frozenset({"monitor", "monitor arm"}): 0.8537,
    frozenset({"screen", "television"}): 0.8156,
    frozenset({"screen", "computer monitor"}): 0.8531,
    frozenset({"water bottle", "thermos"}): 0.8918,
    frozenset({"mechanical keyboard", "keyboard"}): 0.9167,
    frozenset({"coffee mug", "mug"}): 0.9498,
    frozenset({"acoustic guitar", "guitar"}): 0.9477,
}

_NEW = re.compile(r'Is every "([^"]+)" a kind of "([^"]+)"\?')
_OLD = re.compile(r'First name: "([^"]+)"\nSecond name: "([^"]+)"')


class _KindClient:
    """`gist.TierBClient.complete`, answering from tables.

    `kinds`: (a, b) pairs for which "every a is a kind of b" is true (702f's
    question). `old_kinds`: the live Tier B's answers to 702e's question, as
    (specific, general) pairs; defaults to `kinds`."""

    def __init__(self, kinds=(), old_kinds=None):
        self.kinds = set(kinds)
        self.old_kinds = set(self.kinds if old_kinds is None else old_kinds)
        self.calls: list[list[dict]] = []

    def complete(self, messages):
        self.calls.append(messages)
        text = messages[-1]["content"]
        m = _NEW.search(text)
        if m:
            return ("YES" if (m.group(1), m.group(2)) in self.kinds else "NO"), {}, "stop"
        m = _OLD.search(text)
        assert m, text
        first, second = m.group(1), m.group(2)
        if (first, second) in self.old_kinds:
            return "SECOND", {}, "stop"
        if (second, first) in self.old_kinds:
            return "FIRST", {}, "stop"
        return "DIFFERENT", {}, "stop"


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


class _Room:
    """A book, a worker with a stubbed Tier B, and the live pass order."""

    def __init__(self, seed, client, sims=None):
        self.clock = _Clock()
        self.book = voc.TierBook(seed, wall=self.clock, similar=_sims(sims or LIVE_COS))
        self.client = client
        self.worker = voc.VocabularyWorker(_Store(), _Cache(), judge=voc.NameJudge(client))
        self.book.can_judge = True

    def settle(self, rounds: int = 8) -> None:
        for _ in range(rounds):
            voc.exchange(self.book, self.worker)
            self.book.step()
            self.worker.pump()
            self.clock.t += 1.0

    def propose(self, *names: str) -> None:
        self.book.propose(list(names))
        self.settle()


def _refusals(book):
    return [j for j in book.joins if j.get("state") == "refused"]


# ------------------------------------------------------------- (2) no chains

#: Tier B's answers in the live hour, pair by pair: each a "same", the general
#: name the later one. Only record collection / record player was DIFFERENT.
RECORD_KINDS = {
    ("vinyl record", "record player"), ("record player", "record"),
    ("vinyl record", "record"), ("record", "records"), ("record player", "records"),
    ("vinyl record", "records"), ("records", "record collection"),
    ("record", "record collection"), ("vinyl record", "record collection"),
}


#: A chain of MUTUAL verdicts through record, broken by one DIFFERENT pair.
RECORD_MUTUAL = {("record", "records"), ("records", "record"),
                 ("record", "record collection"), ("record collection", "record")}


def test_the_record_chain_is_refused_by_record_collection_and_record_player():
    """The live order: record player listed, then the look proposes vinyl
    record, record, records, record collection, and every pair but one is
    judged a kind. RED on 6baccfe12: the join moved the alias's aliases with it
    and record player ended under record collection. CHANGED BY 702f
    revision: a one-way kind joins nothing at all (a relation), so no chain can
    start; and a chain of MUTUAL verdicts is refused at the first member that
    is not the same name as the newcomer."""
    room = _Room(("record player",), _KindClient(RECORD_KINDS))
    for name in ("vinyl record", "record", "records", "record collection"):
        room.propose(name)
    book = room.book
    assert book.aliases == voc.FIXED_ALIASES
    for name in ("vinyl record", "record", "records", "record collection"):
        assert book.resolve(name) == name
    assert ["vinyl record", "record player"] in book.relations()
    assert ["records", "record collection"] in book.relations()

    room = _Room(("record",), _KindClient(RECORD_MUTUAL))
    room.propose("records")
    room.propose("record collection")
    book = room.book
    assert book.resolve("records") == "record"
    assert book.resolve("record collection") == "record collection"
    (refused,) = _refusals(book)
    assert refused["alias"] == "record collection" and refused["keep"] == "record"
    assert sorted(refused["blocked_by"]) == ["record collection", "records"]
    assert refused["why"] == "different"
    assert any(e["event"] == voc.JOIN_REFUSED_EVENT and e["alias"] == "record collection"
               for e in book.refusal_events)
    v = book.judgements[voc.pair_key("record collection", "records")]
    assert v["verdict"] == "different" and v["question"] == voc.KIND_QUESTION


def test_the_names_under_the_alias_are_put_to_the_judge_never_carried_unasked():
    """CHANGED BY 702f revision: an alias group admits a name only if it is
    the same name as EVERY member, so records / record collection is asked
    (both ways) before record collection may join record's group. RED on
    6baccfe12: the pair was never asked; names rode along with their group."""
    room = _Room(("record",), _KindClient(RECORD_MUTUAL))
    room.propose("records")
    room.propose("record collection")
    asked = {_NEW.search(c[-1]["content"]).groups() for c in room.client.calls
             if _NEW.search(c[-1]["content"])}
    assert {("records", "record collection"), ("record collection", "records")} <= asked \
        or {("record collection", "records"), ("records", "record collection")} <= asked


# ------------------------------------------------------ (1) the kind question

PART_WHOLE = [
    # (specific-ish name proposed, listed name, live 702e "general")
    ("microphone", "microphone arm", "microphone arm"),
    ("vinyl record", "record player", "record player"),
    ("lamp shade", "desk lamp", "desk lamp"),
    ("television", "computer monitor", "computer monitor"),
]


def test_microphone_and_microphone_arm_are_different():
    """A part and its whole, a thing and what holds or plays it, siblings:
    neither is a kind of the other, so nothing is joined and the proposed name
    goes to its trial. RED on 6baccfe12: asked "same kind of thing?", Tier B
    said yes to every one of these, and each was joined."""
    for proposed, listed, old_general in PART_WHOLE:
        old = {(proposed, listed) if old_general == listed else (listed, proposed)}
        room = _Room((listed,), _KindClient(kinds=(), old_kinds=old))
        room.propose(proposed)
        book = room.book
        assert book.resolve(proposed) == proposed, proposed
        assert book.aliases == voc.FIXED_ALIASES, proposed
        assert proposed in book.tier("trial"), proposed
        (v,) = book.judgements.values()
        assert v["verdict"] == "different" and v["question"] == voc.KIND_QUESTION
        # Asked once in each direction, and never again.
        asked = [_NEW.search(c[-1]["content"]).groups() for c in room.client.calls]
        assert sorted(asked) == sorted([(proposed, listed), (listed, proposed)])


def test_the_question_says_what_is_not_a_kind():
    text = json.dumps(voc.NameJudge.messages("microphone", "microphone arm"))
    assert 'Is every \\"microphone\\" a kind of \\"microphone arm\\"?' in text
    for word in ("part", "holds", "plays", "sibling", "goes with"):
        assert word in text, word
    assert voc.JUDGE_REPLIES == ("YES", "NO")


def test_mechanical_keyboard_goes_under_keyboard():
    """Exactly one direction is yes: the kind and its general name. RED on
    6baccfe12: one question, one call; the join rested on "same kind of
    thing", the question that joined parts to wholes. CHANGED BY 702f
    revision: a kind is a RELATION (mechanical keyboard < keyboard), never an
    alias: both names stay their own, so the look's specific name survives."""
    for kind, general in (("mechanical keyboard", "keyboard"), ("coffee mug", "mug"),
                          ("acoustic guitar", "guitar")):
        room = _Room((general,), _KindClient({(kind, general)}))
        room.propose(kind)
        book = room.book
        assert book.resolve(kind) == kind, kind
        assert [j for j in book.joins if j["state"] == "applied"] == []
        assert [kind, general] in book.relations()
        (v,) = book.judgements.values()
        assert v["verdict"] == "kind" and v["specific"] == kind and v["general"] == general
        assert len(room.client.calls) == 2


def test_both_directions_yes_joins_nothing():
    """CHANGED BY 702f revision (was: joins nothing): each a kind of the other
    is one name (MUTUAL), and that is an alias."""
    room = _Room(("keyboard",), _KindClient({("mechanical keyboard", "keyboard"),
                                             ("keyboard", "mechanical keyboard")}))
    room.propose("mechanical keyboard")
    assert room.book.aliases == {**voc.FIXED_ALIASES, "mechanical keyboard": "keyboard"}
    (v,) = room.book.judgements.values()
    assert v["verdict"] == "mutual"


# ------------------------------------------------- (3) the fixed aliases

def test_monitor_stays_under_screen_and_screen_is_never_an_alias():
    """Even with a judge that wrongly says monitor and monitor arm, screen and
    television, are one name: no rule re-points a fixed alias, and a fixed
    keep is never made an alias. RED on 6baccfe12: monitor -> monitor arm,
    water bottle -> thermos, screen -> television within a minute. CHANGED BY
    702f revision: only a mutual verdict can join, so the wrong judge is
    mutual here, and the fixed refusals are also asked of `join` directly."""
    wrong = {("monitor", "monitor arm"), ("monitor arm", "monitor"),
             ("screen", "television"), ("television", "screen"),
             ("water bottle", "thermos"), ("thermos", "water bottle")}
    room = _Room(("screen", "monitor", "bottle", "water bottle"), _KindClient(wrong))
    for name in ("monitor arm", "television", "thermos"):
        room.propose(name)
    book = room.book
    assert book.join("monitor arm", "monitor") is None
    assert book.join("thermos", "water bottle") is None
    assert book.join("television", "screen") is None
    assert book.aliases["monitor"] == "screen"
    assert book.aliases["laptop"] == "screen"
    assert book.aliases["water bottle"] == "bottle"
    assert "screen" not in book.aliases and "bottle" not in book.aliases
    whys = {(r["alias"], r["why"]) for r in _refusals(book)}
    assert ("monitor", "fixed_alias") in whys and ("water bottle", "fixed_alias") in whys
    assert ("screen", "fixed_keep") in whys


def test_a_row_that_overrode_the_fixed_aliases_is_restored_fixed():
    row = {"aliases": {**voc.FIXED_ALIASES, "monitor": "monitor arm",
                       "water bottle": "thermos", "screen": "computer monitor"},
           "book": [], "joins": [], "judgements": {}}
    book = voc.TierBook(("screen",))
    book.restore(row)
    assert {a: book.aliases[a] for a in voc.FIXED_ALIASES} == voc.FIXED_ALIASES
    assert "screen" not in book.aliases
    assert book.resolve("monitor") == "screen"


def test_the_old_question_s_verdicts_are_kept_and_not_read():
    """rule pre_702f: the cache made under 702e's question stays on the row and
    is never read; the pair is asked again under the new one. RED on
    6baccfe12: the old "same" verdict joined bowl of food under bowl with no
    new question asked."""
    old = {"pair": ["bowl", "bowl of food"], "verdict": "same", "general": "bowl",
           "cos": 0.8506, "reply": "FIRST", "at": "2026-12-01T22:05:07Z", "by": "tier_b"}
    row = {"aliases": dict(voc.FIXED_ALIASES), "book": [], "joins": [],
           "judgements": {voc.pair_key("bowl", "bowl of food"): old}}
    client = _KindClient(kinds=())
    room = _Room(("bowl",), client, sims={frozenset({"bowl", "bowl of food"}): 0.8506})
    room.book.restore(row)
    room.propose("bowl of food")
    book = room.book
    assert book.resolve("bowl of food") == "bowl of food"
    kept = book.snapshot()["judgements_pre_702f"][voc.pair_key("bowl", "bowl of food")]
    assert kept["verdict"] == "same" and kept["rule"] == "pre_702f"
    assert len(client.calls) == 2


# ------------------------------------------------- (4) the look's weight

W, H = 1920, 1080
F = (W / 2.0) / math.tan(math.radians(49.0))


def _det(name: str, bearing_deg: float, width_deg: float = 4.0) -> do.ObjectDetection:
    def x(deg: float) -> float:
        return W / 2.0 + F * math.tan(math.radians(deg))

    lo, hi = x(bearing_deg - width_deg / 2.0), x(bearing_deg + width_deg / 2.0)
    return do.ObjectDetection(bbox=(lo, 400.0, hi, 600.0), score=0.9,
                              label=do.normalise(name), raw_label=name)


def _wired(book, clock):
    """An object model wired as the stage wires it: 702e read the book's
    `label_named` (the look's last word per label); 702f hands the look's
    names to `ObjectModel.look`."""
    model = obj.ObjectModel()
    model.wall = clock
    model.look_named = lambda label: book.label_named().get(label)
    return model


def _look(model, book, names):
    book.propose(names)
    look = getattr(model, "look", None)
    if look is not None:
        look([book.label(n) for n in names])


def test_a_look_alternating_two_names_for_one_thing_yields_one_label():
    """One thing; the detector calls it model airplane and spaceship model by
    turns, and the look names it one way then the other every three minutes
    for an hour. One label, both names kept on the thing, no rename storm.
    RED on 6baccfe12: the label followed the look's last word, a rename after
    every look (model_airplane -> spaceship_model 71 times live)."""
    clock = _Clock()
    book = voc.TierBook(("model airplane", "spaceship model"), wall=clock,
                        similar=_sims({}))
    model = _wired(book, clock)
    t, k = 0.0, 0
    for minute in range(60):
        if minute % 3 == 0:
            _look(model, book, ["model airplane" if minute % 6 == 0 else "spaceship model"])
        for _ in range(6):
            name = "model airplane" if k % 2 == 0 else "spaceship model"
            model.sight([_det(name, 10.0)], t, (W, H))
            t, k = t + 10.0, k + 1
            clock.t += 10.0
    (thing,) = model.entities.values()
    assert model.renames <= 1, model.renames
    assert thing.label in ("model_airplane", "spaceship_model")
    assert set(thing.names) == {"model_airplane", "spaceship_model"}
    assert thing.also_called == [n for n in ("model_airplane", "spaceship_model")
                                 if n != thing.label]


def test_the_look_s_steady_name_wins_by_its_weight():
    """The detector says model rocket; the look keeps calling the thing
    microphone arm. The label moves once, when the look's weight passes the
    label's by the margin, and the detector's count never takes it back."""
    clock = _Clock()
    book = voc.TierBook(("model rocket", "microphone arm"), wall=clock, similar=_sims({}))
    model = _wired(book, clock)
    for t in range(30):
        model.sight([_det("model rocket", 10.0)], float(t), (W, H))
    model.sight([_det("microphone arm", 10.0)], 30.0, (W, H))
    for k in range(4):
        clock.t += 180.0
        _look(model, book, ["microphone arm"])
        for t in range(10):
            model.sight([_det("model rocket", 10.0)], 31.0 + 10 * k + t, (W, H))
    (thing,) = model.entities.values()
    assert thing.label == "microphone_arm"
    assert model.renames == 1 and model.rename_events[-1]["why"] == "look"
    assert "model_rocket" in thing.also_called


# ------------------------------------------------------------- unjoin

def test_unjoin_works_as_before():
    """A judged join undone: both names their own, the namings credited
    across it handed back, the pair marked different and never joined again
    by itself. Kept as before: passed on 6baccfe12 too. CHANGED BY 702f
    revision: the join is a mutual one (a kind joins nothing to undo)."""
    both = {("mechanical keyboard", "keyboard"), ("keyboard", "mechanical keyboard")}
    room = _Room(("keyboard",), _KindClient(both))
    room.propose("mechanical keyboard")
    book = room.book
    assert book.resolve("mechanical keyboard") == "keyboard"
    book.propose(["mechanical keyboard", "mechanical keyboard"])
    assert book.unjoin("mechanical keyboard") is True
    assert book.resolve("mechanical keyboard") == "mechanical keyboard"
    assert book.records["mechanical keyboard"].named >= 2
    assert book.judgements[voc.pair_key("keyboard", "mechanical keyboard")]["verdict"] \
        == "different"
    room.propose("mechanical keyboard")
    assert book.resolve("mechanical keyboard") == "mechanical keyboard"
    assert book.unjoin("monitor") is False


# ------------------------------------------------------------- the stage

class _Worker:
    """The vocabulary worker's stage-side surface, with looks queued by hand."""

    cache = None
    judge = None

    def __init__(self):
        self.looks: list[list[str]] = []

    def take(self):
        looks, self.looks = self.looks, []
        return looks, None

    def take_judged(self):
        return []

    def want_judged(self, pairs):
        pass

    def want(self, names):
        pass

    def read_state(self):
        return None

    def publish(self, snapshot):
        pass


def test_the_stage_weighs_the_look_on_the_thing_and_writes_a_refusal_row():
    """Wired end to end: the look's names reach `ObjectModel.look` through
    the book's spelling, the label moves by the look's weight, the weights ride
    the names row, and a refused join is one `objects.join_refused` ledger
    row naming its blocking pair. RED on 6baccfe12: no refusal exists (the
    fixed alias was re-pointed)."""
    from perception import row_keys as pk
    from tests.rules.test_702b_b_the_behaviours_that_lean_on_objects import (
        WALL0,
        _run,
        _stage,
    )
    from tests.rules.test_702b_b_the_behaviours_that_lean_on_objects import _Store as _SStore

    store = _SStore()
    clock = _Clock(WALL0)
    book = voc.TierBook(("model rocket", "microphone arm", "monitor"), wall=clock,
                        similar=_sims({}))
    worker = _Worker()
    stage, det, mono, wall = _stage(("model rocket", "microphone arm", "monitor"),
                                    store=store, vocabulary=(book, worker))
    book._wall = wall
    det.next = [_det("model rocket", 10.0)]
    _run(stage, mono, wall, 5.0)
    det.next = [_det("microphone arm", 10.0)]
    _run(stage, mono, wall, 1.0)
    det.next = [_det("model rocket", 10.0)]
    for _ in range(3):
        worker.looks.append(["microphone arm"])
        _run(stage, mono, wall, 120.0, step=10.0)
    (thing,) = [e for e in stage.model.entities.values() if "model_rocket" in e.names]
    assert thing.label == "microphone_arm"
    renames = [r for r in store.ledger if r["event"] == pk.OBJECT_RENAME]
    assert [r["why"] for r in renames] == ["look"]
    stage._names_persist(force=True)
    row = store.get("state", pk.OBJECT_NAMES_STATE_KEY)["json"]["things"][thing.key]
    assert row["weights"]["microphone_arm"][0] > 1.0      # CHANGED BY 702f revision: one table
    assert row["also_called"] == ["model_rocket"]

    assert book.join("monitor arm", "monitor") is None
    _run(stage, mono, wall, 1.0)
    (refused,) = [r for r in store.ledger if r["event"] == voc.JOIN_REFUSED_EVENT]
    assert refused["alias"] == "monitor" and refused["why"] == "fixed_alias"
    assert refused["blocked_by"] == ["monitor", "screen"]
    assert book.aliases["monitor"] == "screen"
    stage.close()
