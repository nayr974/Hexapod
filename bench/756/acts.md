# 756 offline: the act the slim pass would name, on fifty of his utterances

**NOT RUN: the act column is empty.** Tier B (`http://192.168.88.3:8004`, served name `tier-b`) refused every request with `401 Unauthorized`.
- The quiet gate was met before the run. gx10-1's clock read 2026-12-03T03:07:51Z, and his last voice turn on `reachy` was 51044 at 02:55:26.829Z.
- 50 requests went one at a time, at priority 2, with user tag `bench-756`. Each got the 401.
- To get past it, the bench would have to read Tier B's key out of the environment. That read was denied in this session, and no other route was tried.
- What is needed: permission for the bench to read that one key name, or the bench run from the gateway's own client. Then `python3 -I bench/756/acts_bench.py <utterances.json> bench/756/acts.jsonl` fills the column.

**The prompt is not builder A's.** 751's slim pass was not on any branch reachable from gx10-2. It is written in `acts_bench.py` from the design's F2/F3 (section 3.6).

**The partial is a stand-in.** STT's stable partials are not stored, so each partial below is the first 60% of his final words.

**Source.** His last 50 voice turns on `reachy` with at least 8 words, not superseded, read-only from gx10-1. They run from 48131 (2026-12-01T17:57Z) to the newest.

| turn | ts | partial (what he had said so far) | his whole utterance | act it would name |
|---|---|---|---|---|
| 48131 | 2026-12-01T17:57:44Z | It's my work. I | It's my work. I work at the computer. | not run |
| 48140 | 2026-12-01T18:08:32Z | I don't have a white phone, I | I don't have a white phone, I only have a black phone. | not run |
| 48154 | 2026-12-01T18:17:49Z | Alec has nothing to do with | Alec has nothing to do with how our conversations go. | not run |
| 48208 | 2026-12-01T19:36:36Z | What a useful and | What a useful and articulate and specific comment | not run |
| 48210 | 2026-12-01T19:37:16Z | Hey Owl, what's that thing again, | Hey Owl, what's that thing again, that thing with the stuff? | not run |
| 48222 | 2026-12-01T19:38:38Z | Oh, you want a hint? You | Oh, you want a hint? You didn't give me a hint. | not run |
| 48233 | 2026-12-01T19:39:17Z | That's gonna be a while. We'll | That's gonna be a while. We'll see. I don't know. Weeks. | not run |
| 48241 | 2026-12-01T19:39:57Z | I said I already | I said I already gave you the answer. | not run |
| 48245 | 2026-12-01T19:40:22Z | No, that's not what I told | No, that's not what I told you about your antenna. | not run |
| 48249 | 2026-12-01T19:40:58Z | You say that, but I | You say that, but I don't think you will. | not run |
| 48257 | 2026-12-01T19:50:44Z | It's not, and I'm not | It's not, and I'm not sure anybody said Orion. | not run |
| 48285 | 2026-12-01T21:41:57Z | Stop asking about the | Stop asking about the most retarded, mundane things. | not run |
| 48287 | 2026-12-01T21:42:09Z | I didn't say be quiet, I said | I didn't say be quiet, I said stop pestering me about mundane things. | not run |
| 48297 | 2026-12-01T22:06:25Z | And we both probably | And we both probably get tired at night. | not run |
| 48303 | 2026-12-01T22:18:13Z | What did I say | What did I say about grounding the photo? | not run |
| 48308 | 2026-12-01T22:19:37Z | I'm actually working on fixing that part of you | I'm actually working on fixing that part of you so it doesn't do that, but Yeah. | not run |
| 48804 | 2026-12-02T02:53:20Z | But that at least you can get | But that at least you can get a test for. I know. | not run |
| 48826 | 2026-12-02T03:22:30Z | No, it's usually cooler in the other rooms 'cause | No, it's usually cooler in the other rooms 'cause I have my window partly open. | not run |
| 48924 | 2026-12-02T14:56:44Z | Only on film. I don't even remember | Only on film. I don't even remember what films he was in. | not run |
| 48944 | 2026-12-02T15:03:59Z | I don't know why you were | I don't know why you were looking. That's my coworker. | not run |
| 48946 | 2026-12-02T15:04:11Z | He's a DevOps engineer that | He's a DevOps engineer that uh I contract to. | not run |
| 48956 | 2026-12-02T15:11:36Z | I literally have no idea | I literally have no idea what you're talking about. | not run |
| 50222 | 2026-12-02T18:02:17Z | Had your volume down. I didn't hear you if you asked | Had your volume down. I didn't hear you if you asked it what orange is. What did you say? | not run |
| 50228 | 2026-12-02T18:02:46Z | I don't have a bowl, I | I don't have a bowl, I just have a coffee mug. | not run |
| 50236 | 2026-12-02T18:06:03Z | Well the window's not cracked, but the | Well the window's not cracked, but the window is open behind the blinds. | not run |
| 50265 | 2026-12-02T18:32:11Z | That was not directed at | That was not directed at use or every G. | not run |
| 50274 | 2026-12-02T18:42:51Z | Let me ask you a question. Is it | Let me ask you a question. Is it interesting if I touch my nose? | not run |
| 50278 | 2026-12-02T18:43:15Z | I'm not asking you to do that. I'm asking | I'm not asking you to do that. I'm asking you if inherently it's an interesting thing. | not run |
| 50280 | 2026-12-02T18:43:26Z | So you're asking me questions | So you're asking me questions that are inherently uninteresting. | not run |
| 50282 | 2026-12-02T18:43:40Z | So that's what I mean when I say I don't want those | So that's what I mean when I say I don't want those questions, but I still want you to ask questions. | not run |
| 50613 | 2026-12-02T20:04:18Z | No, good good to | No, good good to know, good to know. | not run |
| 50729 | 2026-12-02T23:54:47Z | You could actually get them | You could actually get them to give you a | not run |
| 50734 | 2026-12-02T23:55:13Z | If he's coming with the | If he's coming with the noise he's coming. Okay. | not run |
| 50736 | 2026-12-02T23:55:17Z | Then you can get those large chart | Then you can get those large chart capture that where it's absolutely catching. | not run |
| 50746 | 2026-12-02T23:56:42Z | Oh, you do need to understand that the integrator | Oh, you do need to understand that the integrator who's setting up the data is | not run |
| 50756 | 2026-12-02T23:57:23Z | It's the same hand for Jackson County, just so | It's the same hand for Jackson County, just so you know, it's the same integration. | not run |
| 50766 | 2026-12-02T23:58:37Z | Anything else exciting to talk | Anything else exciting to talk about the year again? | not run |
| 50768 | 2026-12-03T00:03:07Z | We have way more fun stuff at | We have way more fun stuff at the table in the first year. | not run |
| 50770 | 2026-12-03T00:03:59Z | I'm like, is it over | I'm like, is it over a thousand arguments yet? | not run |
| 50775 | 2026-12-03T00:05:26Z | Brian asked me which change of plastic | Brian asked me which change of plastic or what actually there's like four. | not run |
| 50777 | 2026-12-03T00:05:31Z | There's I guess there's a new | There's I guess there's a new request to pull the | not run |
| 50789 | 2026-12-03T00:06:01Z | But I'm like, well, I think | But I'm like, well, I think I have like first | not run |
| 50791 | 2026-12-03T00:06:10Z | like the least bit of hardware and there's the least | like the least bit of hardware and there's the least bit the software is the most popular software | not run |
| 50797 | 2026-12-03T00:06:34Z | So last but we're | So last but we're gonna just eat now. | not run |
| 50799 | 2026-12-03T00:07:17Z | Yeah, that one's right here at | Yeah, that one's right here at the very end of the | not run |
| 50803 | 2026-12-03T00:07:42Z | I wrote my complaints and I emailed | I wrote my complaints and I emailed these were all in part, so. | not run |
| 50819 | 2026-12-03T00:56:51Z | Do you have a | Do you have a question on your mind? | not run |
| 50821 | 2026-12-03T00:57:20Z | Well, Alec is one of my coworkers, but when I said he was coming over, that's because we were | Well, Alec is one of my coworkers, but when I said he was coming over, that's because we were testing your voice to recognition and just it was a sentence to use. | not run |
| 51034 | 2026-12-03T02:55:00Z | I'm actually good with just the | I'm actually good with just the sausages, I think, for dinner. | not run |
| 51038 | 2026-12-03T02:55:10Z | In fact, I'm feeling like happy right now, and | In fact, I'm feeling like happy right now, and I don't really want any more food. | not run |
