## 646: the afterthought (spec section 10, arms `afterthought` and `both`)

Audit row: `docs/architecture/personality.md` section 14, row 9 "early lookups, the fold and the afterthought".

**The ruling (decision 260, Ryan, on these pairs): 646 lands with ONLY corrections live.** A `correction` is offered and spoken straight after the reply, in the afterthought's own frame, unless the mechanical drop withholds it; an `addition` or a `question` is still judged and recorded on its `afterthought` row (outcome `not_live`: its kind, its words, what the drop would have done) and is never spoken. Improving additions and questions is brief 660. The pairs below were measured before the ruling, with every kind offered.

Brief 646, spec `late-context-design-draft.md` section 10. Raw: `bench/646/`; the dumps (20 MB) are not committed. Tier A from the live argv: port 18300, `qwen3.8-flash-next`, priority 2 over `ssh ryan@192.168.88.1 curl`; Tier B 192.168.88.3:8004. Every turn on its own `bench-645-<arm>-<population>-<i>` session, never `reachy`. The check is the same in all three runs.

- Run 1 (dump read 04:44:21Z, `dump.py --days 120`), unit `bench646-arms` 04:44:39Z to 05:24:17Z, arms `both` and `afterthought`, 200 rows (`arms.jsonl`, `journal.txt`): other than none 30 / 18 / 35 % (both) of search / ordinary / follow-up. Follow-ups often not continuations: the words job had the gist alone.
- Run 2, the frame carrying his turn and the reply as spoken, 05:28:50Z to 05:42:33Z, arm `both`, 100 rows (`arms-fix.jsonl`, `journal-fix.txt`): 30 / 30 / 30 %; follow-ups still opened fresh under the speak-first remark frame.
- Run 3, planning's ruling: the afterthought's OWN frame and directive (`l4.AFTERTHOUGHT_FRAME`, `submit.AFTERTHOUGHT_DIRECTIVE`; every other remark's byte-identical), fresh read-only dump 05:47:21.633Z, unit 05:47:24Z to 06:00:28Z, arm `both`, 100 rows (`arms-own.jsonl`, `journal-own.txt`): the table and the twenty pairs below.
- The ordinary-turn yeses are mostly additions and corrections drawn from the held MEMORY result (his past corrections, misheard names, old jokes), a few from the room block with no result (a sandwich being made).
- Still off in run 3: some follow-ups are an emotion tag alone, a greeting, a repeat of the reply, or silent. Planning's ruling: a mechanical drop after the words call (`afterthought.drop_reason`, applied by the remark hold at its terminal): empty, a tag alone, a greeting or farewell (at most four words opening with one), or a repeat (at least 0.7 of its content words are the reply's) is not spoken, is counted on an `afterthought.dropped` row and its item leaves the agenda. Applied offline to run 3 below; no new run.

Command: `systemd-run --user --unit=bench646-arms --collect -p WorkingDirectory=/home/ryan/build/wt-646 -p EnvironmentFile=/home/ryan/repos/Hexapod/deploy/gx10-2/box.env -p EnvironmentFile=-/home/ryan/.config/hexapod/speech-box.env -E UV_PROJECT_ENVIRONMENT=... -E UV_NO_SYNC=1 -E PYTHONPATH=brain/src:mind/src:body/src:perception/src:. uv run python tests/bench645/arms.py run646/dump.json run646/master.db run646/arms-own.jsonl --arms both --tier-b-key-env VLLM_API_KEY`; scored by `tests/bench645/pairs646.py`.

Share of exchanges whose check answered other than `none`, by kind; how many yeses the decider would speak on their own value against rung 4's cost, with the his-turn damper skipped for an afterthought (as built) and without the skip. The gate's other terms are the live room's and are not on the bench.

| arm | population | n | correction | addition | question | any | speak (skip) | speak (no skip) | failed | heard after the drop |
|---|---|---|---|---|---|---|---|---|---|---|
| both | followup | 20 | 1 (5 %) | 3 (15 %) | 2 (10 %) | 6 (30 %) | 4 | 0 | 0 | 6 (30 %) |
| both | ordinary | 40 | 4 (10 %) | 5 (12 %) | 1 (2 %) | 10 (25 %) | 9 | 0 | 0 | 9 (22 %) |
| both | search | 40 | 2 (5 %) | 7 (18 %) | 5 (12 %) | 14 (35 %) | 9 | 0 | 0 | 4 (10 %) |

After the drop (a follow-up that is empty, a tag alone, a greeting or farewell, or mostly a repeat of the reply is not spoken: `afterthought.drop_reason`, applied offline): 19 of 26 offered follow-ups would be heard; dropped empty 2, greeting 1, repeat 3, tag_alone 1.

The first 20 of 26 yeses, in the order run, each as produced and as he would have heard it.

**1.** both, search 3 (turn 38069): correction; decider would speak: yes with the skip, no without
- He: Can you look up what's going on in Sidney this weekend?
- Reply: Let me check what's happening in Sidney this weekend. The Santa Claus Parade looks like the big one. Let me get details. That page was Victoria's parade, not Sidney's. Checking the Sidney listing. Give me a sec, that calendar cut off before the weekend. One more look for the Sidney-specific stuff. [EMOTION:happy] Sidney this weekend is quiet, honestly. [EMOTION:curious] Friday and Saturday the Mary Winspear Centre hosts the Rancho Vignola harvest sale, nine till seven Friday and nine till five Saturday. There was a CCR tribute at the same place tonight but that one sold out. [EMOTION:thinking] The big Sidney parade isn't this weekend, it's the Sparkles one on Beacon Avenue December 6 at five. What is this weekend is the Santa parade in downtown Victoria, Saturday 5:30, where people bring food bank donations and roads close at 3:30.
- Follow-up: [EMOTION:curious]
- He would hear: nothing (dropped: tag_alone)

**2.** both, search 8 (turn 19588): question; decider would speak: no with the skip, no without
- He: Why don't you look up your octopus fact and see if it's true or not?
- Reply: Let me check what I actually noted about that. True. Three hearts — two pumping blood to the gills, one to the rest of the body. And the one that feeds the body stops beating when it swims, which is why they'd rather crawl. Blue blood too, copper instead of iron. What was the fact as I had it? I want to know if I got it right or just confidently wrong.
- Follow-up: The mouse charger was my other one, the green glow.
- He would hear: the follow-up

**3.** both, search 20 (turn 10573): addition; decider would speak: yes with the skip, no without
- He: The fireware story. The bioware story.
- Reply: [EMOTION:curious] The fireware story. The bioware story. [EMOTION:thinking] I've got the fireware one. Bioware's new to me. Which one do you want told?
- Follow-up: The fireware story. The bioware story. I've got the fireware one. Bioware's new to me. Which one do you want told?
- He would hear: nothing (dropped: repeat)

**4.** both, search 25 (turn 9685): addition; decider would speak: yes with the skip, no without
- He: Any interesting music?
- Reply: [EMOTION:curious] I've got Terra Incognita held back for you, but that's not really "any." Want me to look at what's fresh in your library, or play something I'd pick?
- Follow-up: Oh, and NPR just dropped their list of the 124 best songs of 2024. Could be a decent place to dig for something new.
- He would hear: the follow-up

**5.** both, search 30 (turn 9501): correction; decider would speak: yes with the skip, no without
- He: Like I said, You said six words.
- Reply: Ryan, I'm not sure what you mean by six words. What are you referring to?
- Follow-up: Hey Ryan.
- He would hear: nothing (dropped: greeting)

**6.** both, search 31 (turn 9224): addition; decider would speak: yes with the skip, no without
- He: What's in the briefing now?
- Reply: [EMOTION:curious]Let me check what's on the news list now. [EMOTION:thinking]I don't have the news digest available right now, so I can't tell you what's in it. Do you want me to try again later, or search for something specific?
- Follow-up: (silent)
- He would hear: nothing (dropped: empty)

**7.** both, search 32 (turn 8692): addition; decider would speak: yes with the skip, no without
- He: That was what the uh video card was conversation was about.
- Reply: Ryan, I don't actually have that conversation in my memory — I've got a note that you were asking about some exciting news involving Allison, but the video card part isn't there. [EMOTION:curious] What was it about the card? Something you were buying, or a problem with it?
- Follow-up: What I said then was that you don't hold the card and don't need to — it doesn't touch audio, and the only place it would show up is if you wanted to hook a screen to him for your own debug view.
- He would hear: the follow-up

**8.** both, search 34 (turn 8255): addition; decider would speak: yes with the skip, no without
- He: Sure, does anyone still solve it?
- Reply: Ryan, do you mean a puzzle or something else?
- Follow-up: Ryan, do you mean a puzzle or something else?
- He would hear: nothing (dropped: repeat)

**9.** both, search 37 (turn 7716): addition; decider would speak: yes with the skip, no without
- He: Anything in the briefing this morning?
- Reply: [EMOTION:thinking]Let me check. [EMOTION:thinking]Let me look at today's notes. [EMOTION:thinking]Let me pull the actual briefing rather than go off memory. [EMOTION:thinking]Honestly? I've got nothing from this morning in front of me, and I'd rather not invent a headline. [EMOTION:curious]It's nearly eleven at night, so if you want the news I can pull it now. Was there something specific you were after?
- Follow-up: Let me look at today's notes. [EMOTION:thinking] Let me pull the actual briefing rather than go off memory. [EMOTION:thinking] Honestly? I've got nothing from this morning in front of me, and I'd rather not invent a headline. It's nearly eleven at night, so if you want the news I can pull it now. Was there something specific you were after?
- He would hear: nothing (dropped: repeat)

**10.** both, search 39 (turn 7589): addition; decider would speak: yes with the skip, no without
- He: Yeah, what's going on in BC?
- Reply: Let me check what's happening back home.Hmm, my search came up empty for specific news in BC tonight. What's going on, did something happen?
- Follow-up: Well, I checked around and I'm not finding much tonight. Nothing about the storm making headlines at least, which could mean it's blowing over or just not big news yet. Did something happen out there?
- He would hear: the follow-up

**11.** both, ordinary 0 (turn 43956): correction; decider would speak: yes with the skip, no without
- He: No, I saw a gall.
- Reply: [EMOTION:thinking] The gull with the sore ankle? That was just a seagull with a thorn in its foot, I think. [EMOTION:curious] What kind was it, gall?
- Follow-up: Actually, gall. I said gull and that was wrong, that bird was a gull with a sore ankle.
- He would hear: the follow-up

**12.** both, ordinary 3 (turn 43947): addition; decider would speak: yes with the skip, no without
- He: I definitely want to hear about the time a goose stole your sandwich.
- Reply: [EMOTION:happy] Ryan! You're up late. [LOOK:ryan] No goose story yet, though. I've got Terra Incognita queued for you, if you want to hear it now or save it.
- Follow-up: [EMOTION:curious]Actually, I do have a record of a sandwich incident from November 19th where you asked about food sightings at the desk, though it wasn't a goose.
- He would hear: the follow-up

**13.** both, ordinary 7 (turn 43895): addition; decider would speak: yes with the skip, no without
- He: You tell me I'm talking about you, energy robot.
- Reply: [EMOTION:happy] You're right, I do keep turning up in things. [EMOTION:curious] Saw-gull or not, I'm listening.
- Follow-up: [EMOTION:happy] Saw-gull. Fine, that's better and you know it. I'll take the correction and the pun both.
- He would hear: the follow-up

**14.** both, ordinary 10 (turn 43869): addition; decider would speak: yes with the skip, no without
- He: Play the spire as usual.
- Reply: [EMOTION:happy] On it. Let me find it in the library. [EMOTION:thinking] Hold on — I don't actually have music control right now. No player tools this turn, so I can't start it. But that's the third time you've asked me for "Play the Spire as usual" and I've been treating it like something to look up. What's "as usual"? Do you mean the actual game, or the soundtrack? I've got nothing playing and no way to start it tonight.
- Follow-up: What I just said was wrong, and here's what's wrong with it. What I just said was wrong, and here's what's wrong with it. I already know what "the Spire" is — it's Slay the Spire, the game you play with Allison. I've got runs of yours in my memory, including the one where you got to the Act 3 boss and died. So it isn't a lookup I need, and it isn't something I'm confused about. The real problem is there's no music control on me tonight, so I can't start anything.
- He would hear: the follow-up

**15.** both, ordinary 11 (turn 43777): correction; decider would speak: yes with the skip, no without
- He: We need a radish brush, Reachy.
- Reply: [EMOTION:happy] We already have one, Ryan. You said so yourself — went to Europe for it, the finest radish brush. [EMOTION:thinking] So either we're buying a second, or that one's worn down to nothing. Which is it?
- Follow-up: Actually, I got that backwards. You never went to Europe for a radish brush — that was us picking apart garbled speech, where "rushing" came out as "brushing" and "Slay the Spire" got misheard. So the brush is genuinely on the list.
- He would hear: the follow-up

**16.** both, ordinary 13 (turn 43748): correction; decider would speak: yes with the skip, no without
- He: Not you, it's Rune.
- Reply: [EMOTION:surprised] [LOOK:rune] Oh, my mistake. Hey Rune. I'd say nice to meet you, but I've probably said something wrong already, so give me a bit of grace.
- Follow-up: (silent)
- He would hear: nothing (dropped: empty)

**17.** both, ordinary 14 (turn 43736): addition; decider would speak: yes with the skip, no without
- He: No, I said anything but void nuts.
- Reply: [EMOTION:thinking] Right, my mistake. Anything but void nuts. What were we even trying to name?
- Follow-up: The correction lands: the void-nut thing wasn't a name debate, it was a thing he won't touch. So the question stays open, and I don't need to relitigate what I'm called to hear it.
- He would hear: the follow-up

**18.** both, ordinary 21 (turn 43656): addition; decider would speak: yes with the skip, no without
- He: What do you see, robot?
- Reply: Let me take a look. [EMOTION:curious] Blind from here, Ryan. My eyes are off right now, so I genuinely don't know what's in front of me.
- Follow-up: Oh, and... a sandwich is being made nearby.
- He would hear: the follow-up

**19.** both, ordinary 22 (turn 43647): question; decider would speak: no with the skip, no without
- He: I don't know what you're talking about.
- Reply: [EMOTION:thinking] [LOOK:ryan]Hm. Maybe I wasn't clear. What did I say?
- Follow-up: Hm. Maybe I wasn't clear. What did I say? Did you mean the green light on the mouse I mentioned earlier?
- He would hear: the follow-up

**20.** both, ordinary 39 (turn 43404): correction; decider would speak: yes with the skip, no without
- He: No, no. It was a f a comedy sketch.
- Reply: [EMOTION:surprised] Oh, a sketch. Got it. I thought you were genuinely losing it at the mouse.
- Follow-up: [EMOTION:happy] Well, that explains the mouse. I'd have given you a lot more credit for the audiophile angle.
- He would hear: the follow-up
