# 839: F8 against N4 (MTP 0), the requests whose key fields differ

## late_context-00
- F8: `{"web_query": "", "memory_query": ""}`
- N4: `{"web_query": "Halloween date 2024", "memory_query": ""}`

## late_context-01
- F8: `{"web_query": "", "memory_query": "bulldock"}`
- N4: `{"web_query": "bulldock meaning", "memory_query": ""}`

## late_context-02
- F8: `{"web_query": "", "memory_query": ""}`
- N4: `{"web_query": "food poisoning symptoms treatment", "memory_query": ""}`

## late_context_partial-02
- F8: `{"web_query": "", "memory_query": "", "react": {"act": "tilt", "emotion": "confused"}}`
- N4: `{"web_query": "food poisoning symptoms treatment", "memory_query": "", "react": {"act": "tilt", "emotion": "confused"}}`

## thread_note-01
- F8: `{"on": "email and ratchet supplies", "open": [], "speakers": ["speaker_1", "someone", "Ryan"], "to_me": "no", "role": "beside", "move": "rest"}`
- N4: `{"on": "email and ratchet supplies", "open": [], "speakers": ["speaker_1", "someone", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`

## thread_note-04
- F8: `{"on": "unclear — something about two o'clock and reading", "open": [], "speakers": ["speaker_1", "robot", "Ryan"], "to_me": "unclear", "role": "in", "move": "rest"}`
- N4: `{"on": "unclear topic — speaker_1 mentioned being late and reading something", "open": [], "speakers": ["speaker_1", "Ryan"], "to_me": "no", "role": "beside", "move": "rest"}`

## thread_note-05
- F8: `{"on": "Slay the Spire run last night", "open": [], "speakers": ["speaker_1", "Ryan"], "to_me": "no", "role": "in", "move": "follow"}`
- N4: `{"on": "StS2 Act 3 boss run", "open": [], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "follow"}`

## thread_note-06
- F8: `{"on": "going to bed", "open": [], "speakers": ["speaker_1", "someone", "robot", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`
- N4: `{"on": "going to bed", "open": [], "speakers": ["speaker_1", "someone", "robot", "Ryan"], "to_me": "yes", "role": "in", "move": "rest"}`

## thread_note-11
- F8: `{"on": "dinner plans", "open": [], "speakers": ["robot", "someone", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "follow"}`
- N4: `{"on": "dinner plans", "open": [{"kind": "asked", "cite": 51037, "what": "what he's actually having for dinner"}], "speakers": ["robot", "someone", "speaker_1", "Ryan"], "to_me": "unclear", "role": "in", "move": "ask"}`

