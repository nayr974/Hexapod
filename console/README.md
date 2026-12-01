# console

**Not a Python package, and not a JavaScript project either.**
`REWRITE-PLAN.md` section 4:

> `console/` — the SPA, fed by the brain's API and event stream

## The toolchain (task 13 Part B)

There isn't one. `index.html` is the whole application: one file, inline
`<style>` and one inline script, vanilla ES2017 with `fetch` and
`EventSource`. No bundler, no `package.json`, no lockfile, no `make` target,
no `node` — node is not installed on the GX10 and `REWRITE-PLAN.md` 6.5 names
"no build step" as a property worth keeping. Editing this file is deploying
it: `StaticFiles` reads it from disk per request, so a change is live on the
next reload with no brain restart.

**Nothing is fetched from outside this box.** No CDN, no web font, no image
host: the LAN has no internet guarantee and a console that needs one is a
console that is down when it matters. The page declares its own
`Content-Security-Policy`, `default-src 'self'`, with `'unsafe-inline'` only
because the app *is* the inline style and script of this file.
`tests/contract/test_console_spa.py` asserts all of that.

## Serving

`brain.console.mount_console` mounts this directory at `/console/` on the
brain's own listener — `http://<host>:18792/console/`, the same port as
`/robot`, `/v1/realtime`, `/health` and `/api/*`. `BRAIN_HOST` on this box is
`127.0.0.1,10.0.0.44,10.0.0.42`. `CONSOLE_DIR` overrides the directory and
`CONSOLE_STATIC=0` turns the static mount off.

The bundle itself is served **unauthenticated** — it is HTML and JavaScript
and carries no data (`docs/contracts/console-api.md` rule 6). Every `/api/*`
request it then makes carries the bearer token.

## The token

`CONSOLE_TOKEN`, from `~/.config/hexapod/brain.env` (mode 600, never in this
repo). The page asks for it on first load and keeps it in **`sessionStorage`
for that tab only**: not `localStorage`, not a cookie, not the URL, not disk.
A `401` drops it and asks again; the `lock` button drops it on demand.

One exception, and it is the contract's: `GET /api/events` is opened with
`EventSource`, which cannot set a request header, so the token travels as
`?token=` on that one subresource request — the carrier
`docs/contracts/console-api.md` defines for exactly this, scrubbed from every
log line by `brain.app.install_token_masking`. It is never the document's own
address and never reaches the DOM.

## The views

Three modes, one address space. Task 117 consolidated the views of the three
eras (the Phase 2 wall, the Organism, and task 114/116's additions): where the
console had two of something, the Organism's is the one that stayed.

| mode | tabs | notes |
|---|---|---|
| **Home** | Organism, World, Perceive, Feel, Think, Act, Remember | the map and the six domain pages. Room, Faults, Affect, Route, Speech, Nights, Topic pages and Soul are a domain section's own page (`nav: false`); their old `#/room`-style addresses still land, drawn under the map |
| **Live** | Overview, Transcript, Prompt, Ledgers | the debugging wall. Transcript is the view `#/live` (`GET /api/events`, `/api/turns`, `/api/runs`, the gate trace) |
| **Settings** | Robot, People, Speakers, Voice, Hearing, Danger, Jobs, Knobs, Health | the switchboard: every control is here. Since brief 649 (decision 250) a setting is ALSO edited beside the faculty it tunes, through the same component; Danger, the units' start, stop and restart, and the token are here alone. The Robot page's "Not built here" card names what is still not built |

One of each, since task 117:

- **a person page**: `#/world/person/<key>`, which also shows what the camera
  saw when an unnamed pid was minted, and the wakes;
- **a transcript**: `transcript()` draws both the chat panel and Live's
  Transcript, with the task 51 rules in one place;
- **a camera picture**: the camera strip (frame plus face boxes), used by
  Perceive › Camera and World › Room;
- **a units table**: `unitsTable()` on Overview, and on Robot with the
  start / stop / restart buttons. It lists this box's own units only
  (perception, brain);
- **an engines table**: `enginesTable()` on Overview, with probe bodies on
  Health. Tier A, Tier B, TTS and STT are read at the addresses the brain's
  config names, and have no buttons (task 118);
- **a mute and volume**: the top bar;
- **a knob control**: `knobTable()`. Settings › Knobs draws every declared knob
  through it, and a faculty's page draws the few that tune it (the section's
  `knobs`): one editor, one `PUT /api/knobs/{name}`, and a `knob` event on the
  stream redraws the value in both (brief 649, decision 250);
- **a gate trace**: `gateRows()` and `gateTrace()`, on Live › Transcript and on
  Perceive › Was that for me?;
- **an outside-services table**: `integrationsTable()`, on Live › Overview and
  on Act › Tools;
- **an inner-life fetch**: `innerLife()`, for the chat, Live's transcript and
  the two Think cards;
- **a health dot**: the top bar's, the worst of every reading `/api/health`
  carries (brain, store, units, engines), polled on every page, with a
  popover listing each (task 120);
- **a poller shape**: `every()`. Every view's interval goes through it, so the
  Pause button and a hidden tab stop all of them.

`tests/contract/test_console_spa.py:VIEW_IDS` is the list of views that is kept
true, because a test asserts it against the file.

## The Organism View (task 112, rebuilt in task 114)

Three modes over one address space (`#/<view>`, A.1, Ryan: "One page"):
**Home** is the organism, **Live** the debugging wall the tables above
describe, **Settings** the robot controls, jobs, knobs and health.

Home is RRRobot's web2 console as it was built, not as its spec listed it
(`docs/tasks/114-console-organism-port.md` is the reading of that code):

| address | what it is |
|---|---|
| `#/home` | the map (WORLD, PERCEIVE, FEEL, THINK, ACT, REMEMBER), and under every node a column of summaries, one per child page |
| `#/<domain>` | the map with that node active and one column per child page hanging off it |
| `#/<domain>/<page>` | a child page: the map as the way back, the sibling pages, the section in full with its raw JSON, the settings that tune it, and where one exists the full page (Room, Faults, Affect, Route, Prompt, Transcript, Speech, Nights, Topic pages, Soul; and the Settings pages People, Hearing, Speakers, Voice and Jobs) |
| `#/world/obj/<key>`, `#/world/person/<key>`, `#/think/<mind domain>` | entity and mind domain pages, under the map |

A dot travelling a wire is a message between two layers, drawn from the event
stream (`run_state`, `assistant_delta`, `frame`, `turn`) or from what changed
between two overview polls; the stream has no `perception` or `mood`
producer, and the page says so. Since slice 3 there is an eighth wire,
Remember back to Think, and three dots no stream event carries yet (the
plan's 7.11): a line heard and left stops at Perceive (the poll's count went
up), and an emotion or tone played and a recall are drawn when their card's
own read holds a newer row, so they can be two minutes late. A summary whose content changes flashes and
sends a dot up to its node. Summaries carry counts, labels, ages and shapes,
never his words; the pages that show text are the ones that always have.

### Three levels (brief 649, decisions 248 and 250)

Ryan: "All robot functions should live on the Organism view. As much as
possible should live on all three levels, in different levels of detail." So
every section of the `DOMAINS` table is a **page**, has a **card** (its
summary) and names the **figure on the map** that carries it:

| in a section | what it says |
|---|---|
| `fig: "<row>"` | the map row that carries this card, one the overview poll feeds (`NODES[...].rows`, read through `CELL`): every five seconds, on every page |
| `fig: ["<row>", from]` | a map row this card feeds from its own read (`NODES[...].fed`): drawn on Home, every two minutes with the cards. Fifteen, each because the poll's reads cannot reach the reading (below) |
| `nofig: "<why>"` | a card with no figure, with its reason. Two, held by name in the test: Soul and Kinds of thought |
| `flow: ["<dot>", key]` | *(slice 3)* a dot the map draws when this card's own read holds something newer than its last read did: `key` is the newest row's stamp. Two: Expression (Act out to World) and Recall (Remember back to Think) |
| `was: [...]` | the addresses of the cards this one took in, which still land here |
| `knobs: [...]` | the settings that tune this faculty, drawn on its page by `knobTable()` |
| `view`, `also` | pages already built for it, drawn under the card by their own `render` (the same component Live or Settings draws) |
| `over`, `under`, `gload` | the live rows from the poll, a slower part under them, and the read that part needs |

`test_every_page_under_home_has_a_card_and_a_map_figure` fails on a section
with no figure, a figure with no feeder, a `nav: false` page under no card, or
a kind of thought with no card.

**The one poll feeds the map (slice 2, the plan's 7.1).** Slice 1 drew 22
figures from the cards' own reads because `/api/overview` served none of
them. The poll serves fourteen now (`docs/contracts/console-api.md`, "The
map's figures") and the map reads those from it, with the new figures the
plan lists for each stage: who is here by name, the last arrival and
departure, music, who is attentive; when it last heard something; a doze
against the night's sleep, the sleep need, the mood's trend; the agenda, its
own last pass and how it ended, what it noticed; the body app and its last
status frame, when it last spoke, replies heard today, who the head looks at
and how far it is from where it was sent, tool calls today; last night's
steps. Eight figures stayed with their cards, slice 3 added three more,
slice 4 two, slice 5 two and slice 6 one; the sixteen are held by name in
`test_no_map_figure_is_fed_by_a_card_but_the_ones_named`:

| figure | why the poll cannot serve it |
|---|---|
| Think: decided | the newest decision is a `route` or `intent` ledger row, and the poll's one ledger read is perception's |
| Think: told | the last prompt is held in memory by the assembler |
| Think: curiosities | one `state` row each under a key prefix: a scan, where the poll reads `state` once by exact key |
| Act: first sound | a series drawn from the gateway's ledger rows |
| Act: voice | a setting's truth is the running process's value, which `/api/knobs` overlays on the stored row |
| Remember: topic pages, links | one `state` row per page under a key prefix |
| Remember: store | the size of the database file, which `/api/health` reads |
| Perceive: senses; Act: expressed; Remember: recalled | *(slice 3)* each is the newest of some `gateway` ledger rows asked for by event, and the poll's one ledger read is perception's newest rows: a second source is a second query on the table |

| Think: questions; Think: spoke up | *(slice 4)* the curiosities it keeps to ask him are `state` rows, one each, read by their status: a second query on `state`. Its newest act of its own is a `social` ledger row |
| Act: release; Perceive: new ids | *(slice 5)* the countdown to the mute coming off is the brain's own derivation from his last departure, walked by event and stored nowhere. The face ids created today are one event's rows counted by the day, where the poll's one ledger read is minutes of everything perception wrote |
| Think: realizations | *(slice 6)* the loom's open realizations are `state` rows, one each under a key prefix, as the curiosities are: a scan |

A figure the API sends as `null` is a dash with the API's reason on hover,
never a zero. A brain older than a figure does not send its key at all, and
the dash then says the brain does not serve it. ("Questions" on Think was a
poll row that was a dash for ever: `think.questions_n` stays `null` on the
overview, and since slice 4 the figure is fed by the Questions for him card.)

The cards, by stage (old addresses in brackets still land):

| stage | cards |
|---|---|
| World | Room, Comings and goings, Objects, People (also Settings › People), Music, Seen activities |
| Perceive | Camera, Faces, Scene (`describes`), Hearing (the day's lines taken, overheard, dropped and merged; also Settings › Hearing and Speakers), Was that for me? (the four gate settings beside it; also Live's gate trace), Body senses, Faults |
| Feel | Mood (`mood-now`, `valence`, `arousal`), What moved it (and how each exchange landed), Drives, Rest and sleep (`rest`), Body feel, Opinions, Tastes, Interests |
| Think | Agenda, Speaking up, What he answers, Decisions, Its own thinking, Noticed, Questions for him, Curiosities, Reverie, Preoccupation (`preoccupation-row`), Realizations, Goals, Beliefs, Intentions, Tasks, Rituals, Its own activities, Rhythm (`rhythm-row`), Expectation, What it was told (the reply settings beside it), Soul, Kinds of thought (`domains`) |
| Act | Conversation, Speech today, Runs, Speed (`first-sound`, `time-to-first-token`, `total-run-time`, `where-the-time-went`), Voice and sounds (also Settings › Voice; the sound levels beside it), Mute, Head and gaze (`body-pose`), Movement limits (also Settings › Health's Body card), Expression, Tools (per tool and day; the outside services) |
| Remember | Last night (the Nights page; also Settings › Jobs), Soul (the text, each sentence with whose it is and its strength, what it stands on, the changes waiting for him: the first three and every change to a seeded sentence, and the versions), Becoming, Episodes (`chapters`), People it knows (`people`), Notes, Topic pages, Links, Recall (its time limit beside it), Store |

A card for a faculty whose switch is off in the running brain says "switched
off", read from `/api/health` or `/api/knobs` and never assumed; a reading
that is not served says which gap of the plan
(`docs/tasks/drafts/console-organism-refinement.md` section 7) it waits on.
The loose Quiet card is gone: what it read is on Mute, Rest and sleep and Was
that for me?.

**Ledger rows by event (slice 3, the plan's 7.2).** Five cards read
`GET /api/ledger` by event, with a count per UTC day (`byEvent()`): Body
senses (`body.doa`, `body.touch`, `body.gesture`), Expression (`body.emotion`,
`body.sfx`, `body.sfx_suppressed`, and `social.openness`), Recall (`recall`),
Hearing's lines not taken (`turn_dropped`, `turn_merged`, `stt_name_fixup`,
`echo_suppressed`) and What moved it (`mood.exchange`). Each event was read
at its writer, and the card says "no source" for what the writer does not
record: a bump (nothing in the body sends the frame), the gesture and eyes
the body played for an emotion (it reports neither back), which clip a tone
was, and what kind each thing recall found was. Head touch is the body's own
switch (`BODY_TOUCH`) and its status frame does not carry it, so Body senses
cannot say "switched off" for touch: with no touch ever recorded it says the
switch is not reported. Body senses also shows soma's disk vital for both boxes at all three
depths (the map's figure, the summary and the page): this box's root and
gx10-2's, the box that carries the voice (661b), read off `/api/mind/affect`. The gate trace asks for `kind=gate`, so it is the
newest gate decisions and no longer whatever the body's telemetry left of
the newest rows. A brain older than the filter ignores it; its answer names
no `filter`, and each card then says the brain does not serve rows by event
instead of drawing the wrong rows.

**The agenda, speaking up, addressing and the questions (slice 4, the plan's
7.3, 7.4 and 7.10).** Four cards, each over ONE route of its own
(`brain/console/social_views.py`; the contract has what each reads): Think ›
Agenda (`/api/mind/agenda`: what it means to bring up, in the decider's own
order, each item with what holds it down, what was raised and how he
answered, what is cooling), Think › Speaking up (`/api/social/speaking_up`:
each decision of the one decider as a sentence, acted, held or declined, with
the reason its row carries and the gate's draws), Perceive › Was that for me?
(`/api/social/addressing`: since when the conversation is open and what
opened it, each line taken or left as a sentence with the empty-room rule's
refusals marked, the day's counts, the dismissals; the first version's raw
gate trace stays on Live) and Think › Questions for him
(`/api/mind/questions`: the curiosities it will settle by asking him,
loudest first, which are held while he cannot be asked, which he answered,
and what it has worked out for itself). The Curiosities page gains how every
open one will be settled. A sentence is the server's, built from a row's
closed words; a summary card prints counts, labels and ages, and the pages
show the words (a subject, a want, a question), as the curiosity pages do.

What the page says plainly: a brain older than these routes answers 404 for
them, and each card then says the brain does not serve it (not "nothing
written yet"). The agenda is "switched off" where the brain did not register
the `mind_agenda` job (it is registered only where the robot may speak up),
and speaking up where the one decider is not running; both are read from
`/api/health`. One thing the plan names has no source and says so: the
question holding the floor (worked out for each line it hears and stored
nowhere; `social.question_left` is the question the room last emptied on).
A `curiosity.answered` row is one judgement of an exchange, not one answer:
the page lists the questions he answered from their own resolved records and
the judgements beside them.
The seconds left in the reply window are the running brain's (the state
row's stamps are on the gate's monotonic clock), so the page reads them from
`/api/health` and "since when" from the transition row. No setting was added:
the agenda and the decider have no knob the brain declares, and the four
gate settings stay beside Was that for me?.

**Rest and the mute; the scene, faces, comings and goings, music, tools
(slice 5, the plan's 7.5, 7.6 and 7.8).** Seven cards, each over ONE route of
its own (`brain/console/rest_views.py`, `world_views.py`; the contract has
what each reads), through the same reader as slice 4's. Where the poll
already serves the live reading the card's top rows are the poll's and the
route's part is under them:

| card | the poll's rows | from its route | its page |
|---|---|---|---|
| Feel › Rest and sleep (`/api/body/rest`) | awake, dozing or asleep; the sleep need; depth | since when, what last changed it, the day as a small ribbon | the last 24 hours as one ribbon of awake, dozing, asleep and "no reading"; each change in a sentence with its cause; the sleep need over the day |
| Act › Mute (`/api/body/mute`) | muted or live | who set it, since when, the countdown | each mute and release in a sentence (the console, two knocks, his voice, his leaving); the rule of the release in words |
| World › Comings and goings (`/api/perception/comings`) | the last arrival and departure | arrivals and departures today, people seen | who was in view when, a strip a person; each arrival, departure and return |
| World › Music (`/api/mind/music`) | playing or not | the last track's age, tracks and artists today, the scrobbler's last look, the music service | the day's listening by title, the last night's summary |
| Perceive › Scene (`/api/perception/scene`) | the description's age, the describe rate | the activity word, scene events and describes today | the description in words, what is happening, the scene events, and the describes' timing table (the Describes card it took in) |
| Perceive › Faces (`/api/perception/identities`) | | faces in view; ids created, recognised and re-keyed today | each as a sentence, linked to its person |
| Act › Tools (`/api/tools/usage`) | | calls and failures today, the busiest tools, services up | per tool and day, the outside services, and the newest calls |

What the page says plainly. SINCE WHEN the robot has been asleep is the
stamp of the `body.rest` row that first shows it: no state row holds it, and
the top bar's rest chip no longer says "since" about `mind.rest_beats`'
stamp, which is when that job last looked. THE CAUSE of a change is the rest
beat's, so a change with no beat beside it names none. THE COUNTDOWN is the
brain's own (`presence.due_leave`), counted down on the page from the
brain's figure by time passed since the read; a card re-reads every two
minutes, so the page also prints the clock time it comes off. The map's
"release" figure and Faces' "new ids" are fed by their cards. A merge of two
face ids has no event and says "no source". The rest gate's mode stays
beside the gates (a setting has one home), and the Rest page links to it;
the mute's switch stays the top bar's. "Switched off" is said for the rest
gate (`gate.rest` off holds it awake), the rest watcher, the mind's tick
that takes the mute off, and the scrobbler, each from `/api/health`.

**More kinds of thought, and the charts (slice 6, the plan's 7.9 and 7.7).**
Eleven cards, each a domain of `GET /api/mind/domain/{name}`
(`brain/console/faculty_views.py`; the contract has what each reads), read
through the same reader as slices 4 and 5 (`facultyRead`), so a brain older
than the name says so. A card draws the route's `summary`; its page is the
domain's own (`#/<stage>/<card>`, and `#/think/<domain>` from Kinds of
thought), which draws that faculty's block: its figures and its members in
their own columns.

| card | domain | the card | its page |
|---|---|---|---|
| World › Seen activities | `seen_activity` | phrases it knows him by, sightings, today's confirmed, new and returning | each phrase by hour with how often and when; under it, what surfaced as new or returning (`rhythm` rows) |
| Feel › Body feel | `soma` | each of the five vitals: ok, degraded, unknown or off; when they were last read | each vital with since when, the reading behind it and the line it is told |
| Feel › Tastes | `taste` | likes, dislikes, those not yet felt, themes | each taste, strongest felt first, with charge, confidence and where it came from |
| Feel › Interests | `interests` | held, at its core, about itself, faded; the last nightly pass | each interest with its charge now and when last touched |
| Think › What he answers | `motive_gains` | the reasons it has for speaking up: followed, learned, answered more or less | each reason with what it is worth and how often he answers it |
| Think › Realizations | `loom` | open now, the newest, last night's count | each realization in full (reverie's twin: the same list every domain page draws) |
| Think › Rituals | `rituals` | how many, how many are alive, when one was last given and last claimed | each ritual with what it comes round on, when it was last given, the days it was |
| Think › Its own activities | `activity` | *(the poll)* what it is doing and since when; why, what came before | the four activities and when each was last begun or ended; under it, each start and stop (`social` rows) |
| Think › Expectation | `predict` | forecasts open and scored, whether they beat the usual day, surprises | what it expects of the next fifteen minutes, what surprised it, each scored forecast in a sentence |
| Remember › People it knows (`people`) | `people` | *(the poll)* people seen; records, facts kept, the newest fact | a person a row: familiarity, warmth, what it knows, how its answers and approaches land |
| Remember › Notes | `correspond` | whether a note waits, how many things it reports, when it was written | the note, and what it counted |

Ten of the eleven name a figure the poll serves (eight new: seen doing, body
feel, tastes, interests, rituals, doing, expectation, note; and people and
agenda); Realizations feeds its own. "Switched off" is said for the
activities, the forecaster, the loom, the verdict miner behind Tastes, the
soma and rhythm jobs and the gains' own switch, each from what the running
brain reports; no setting in `/api/knobs` tunes any of these faculties, so no
card draws one. NO SOURCE, and said so: the day notes (files, in no store
row), a chart of the head's gap (only the current value is kept) and eras
(nothing can write that row; `mind.eras` is not served).

THE CHARTS. Every series the brain serves is a chart on a card's page now,
read one at a time (`chartCards`): the mood's slow and fast layers on Mood,
the three needs on Drives, the rest gate's depth and sleep need on Rest and
sleep, replies heard and attempted a day on Speech today, and the
attach-anchored first sound on Speed. The felt mood's two series stay the
Affect page's, drawn from its own route.

**Real dots, "Just now", and four smaller things (slice 7, the plan's 7.11
and its section 5).** A dot on a wire is drawn from the event of the row it
stands for, as the brain writes it: `perception` (someone arriving, leaving
or coming back, a scene event, a new description) goes World to Perceive;
`gate` with a line left stops at Perceive, dim (a line taken is its
`user_message` frame, as before); `mood` goes Perceive to Feel for an
exchange judged to have moved it and Feel to Think when the mood row moves;
`pass` rings Think; `act` goes Think to Act, or flashes Think for an occasion
it held or was refused at; `expression` goes Act to World; `recall` comes
back from Remember to Think. The brain names the events it sends on `hello`
(`dots`), and for a brain that names them the poll's rule for the same dot
and the Expression and Recall cards' late dots are not drawn. A brain from
before the slice names none: the page says which events it lacks and goes on
inferring those dots from two polls and from the cards' reads. One dot is
partial and the page says so: a sight that moves the mood has no row of its
own.

| on Home | what | from |
|---|---|---|
| Just now (above the map) | what it is doing this moment: awake, dozing or asleep; listening or muted; speaking, or working on a reply; thinking to itself; who the conversation is open with; who the head looks at; what it is doing for itself | the poll, with speech and a reply under way brought forward by the stream |
| | the last ten things that happened, each with its age: a line taken or left and why, someone arriving or leaving, a scene event, the mood moving, something noticed (its kind), a pass ending (its trigger), an act of its own or one it held and why, a recall, an emotion or a tone, a tool called (its name), a reply ending, a setting written | one stream event a line; the same thing again raises a count; grey lines are the poll's "last time" |

The strip prints an event's closed words and counts and nothing else: never
a word of his, a tool's arguments or anything of a pass. It is kept outside
the view, so lines gathered on another page are there on Home; nothing is
stored. Its reasons for a line left are the brain's own table
(`social_views.ADDRESSING_WORDS`), held equal by test, which is the plan's
"Why not?" for hearing; an occasion it held or was refused at carries its
leading reason, which is "Why not?" for speaking up.

Also from section 5: a card whose reading is not being refreshed is dimmed
(the poll paused, failing or late; a card's own read failed or five minutes
old); the mic button counts down to the mute coming off (`/api/body/mute`,
read once a minute while muted and at no other time); Think > Speaking up
gains a score, of its acts of the week how many were judged and how they
landed (`score` on `/api/social/speaking_up`).

More of the stream moves the map than before: something `noticed` and a pass
on the robot's own session ring Think (a pass used to draw a reply being
kept), a `job` row flashes Remember, a `knob` flashes the stage whose card
draws that setting, and an `integration` flashes Act. The Act stage turns red
when the last run's state is `ERROR`, the store's own word for it, and since
slice 2 that run is the conversation's own: a pass of the robot's thinking
that failed is printed on Think's "own thought" row and leaves Act alone. The
session chip in the top bar is filled by the health dot's read on every
page.

`bench/114/cloud/look.mjs` renders every page headless against a seeded and
an empty throwaway brain (`look_server.py`, loopback only); it uses node, which
is a bench tool on a machine that has it and never part of the bundle.

On every page (task 114 Part D, Ryan 2026-09-29):

| where | what | routes |
|---|---|---|
| top bar | the mic switch and the speaker volume; the same `MuteSwitch` and volume path as Settings › Robot. The slider sends on release only | `POST /api/robot/{mute,unmute,volume}`, `GET /api/state/knobs/robot.volume` |
| bottom right | the conversation panel: his turns and the robot's replies as the engine writes them, and a box that SENDS a typed message as a `web` turn the robot answers aloud. Folded until opened; `pin` docks it as a side panel (this tab only) | `POST /api/message`, `GET /api/turns`, the event stream |
| Perceive › Camera, and its Home summary | the camera frame with perception's face boxes drawn over it, and a radar of the room in the body frame with the camera's cone. Only a body-frame bearing is placed; a camera-only one is counted, not drawn | `GET /api/perception/frame`, `GET /api/perception/faces.json?from=console` (never counted as the robot's pulls), `GET /api/perception/room` |

The frame is shown as a `blob:` URL, so the CSP's `img-src` carries `blob:`;
before that, the Room view's thumbnail was refused and had never shown.

Settings also holds (task 116). People, Speakers, Voice and Hearing are drawn
under their stages as well since brief 649, by the same view:

| page | what |
|---|---|
| People | the gallery: named people (no picture, by task 35 Part D's rule) and unnamed ones with the crop from when each was first seen, and a box to name them (`enrolled_by = console`, through the enrolment tool's own writer) |
| Speakers | voice turns with a diarizer tag, each with a box to name that turn's voice (`POST /api/speakers/{id}/relabel` with the whole `<epoch>:<turn>:<tag>` key, never the bare tag), and the names given so far |
| Voice | the four speech knobs, and a clone form drawn only when `/api/health` carries `voice_clone` (the brain forwards the clip to gx10-2's `POST /voices`; the voice is spoken after gx10-2 restarts its speech unit) |
| Hearing | the built-in hearing fixes (read-only) and a console table the brain applies after them |
| Danger | a new conversation, restarting the robot app (the daemon's two-call way back), and the memory wipe (dry run, typed phrase, backup, done by a detached process; RYAN-DECISIONS 23) |
