# 783 disagreements: live (Qwen3.6-35B-A3B) against Qwen4-35B-A3B (MTP 0)

Key per family: afterthought (kind, agenda_item); late_context (web_query non-empty, memory_query non-empty); late_context_partial (web non-empty, memory non-empty, react non-empty); thread_note (to_me, role, move)

## afterthought: key agrees 9/12, exact 9/12

### afterthought-01 (exchange afterthought-01)
- live:  `{"kind": "correction", "gist": "Bulldock is not a dog; it is a common name for the plant *Arctium lappa* (burdock).", "agenda_item": false, "tool": "", "bears_on": "That's the dog one, right?"}`
- qwen4: `{"kind": "none", "gist": "", "agenda_item": false, "tool": "", "bears_on": ""}`

### afterthought-03 (exchange afterthought-03)
- live:  `{"kind": "correction", "gist": "The robot claims to be chasing a bug in its own memory, but it has no internal memory or self-awareness to possess bugs; it is a stateless tool.", "agenda_item": false, "tool": "", "bears_on": "Chasing a bug in my own memory"}`
- qwen4: `{"kind": "none", "gist": "", "agenda_item": false, "tool": "", "bears_on": ""}`

### afterthought-10 (exchange afterthought-10)
- live:  `{"kind": "correction", "gist": "The game is called 'Slay the Spire', not 'Slight Ispire'.", "agenda_item": false, "tool": "", "bears_on": "Right, Slay the Spire."}`
- qwen4: `{"kind": "none", "gist": "", "agenda_item": false, "tool": "", "bears_on": ""}`

## late_context: key agrees 8/12, exact 7/12

### late_context-02 (exchange late_context-02)
- live:  `{"web_query": "", "memory_query": ""}`
- qwen4: `{"web_query": "food poisoning symptoms what to do", "memory_query": ""}`

### late_context-05 (exchange late_context-05)
- live:  `{"web_query": "", "memory_query": "Slay the Spire Act 3 boss"}`
- qwen4: `{"web_query": "Slave the Spire game Act 3 boss", "memory_query": ""}`

### late_context-10 (exchange late_context-10)
- live:  `{"web_query": "Slight Ispire game", "memory_query": ""}`
- qwen4: `{"web_query": "", "memory_query": "Slight Ispire game ball"}`

### late_context-11 (exchange late_context-11)
- live:  `{"web_query": "", "memory_query": "sausages dinner"}`
- qwen4: `{"web_query": "", "memory_query": ""}`

## late_context_partial: key agrees 8/12, exact 3/12

### late_context_partial-02 (exchange late_context_partial-02)
- live:  `{"web_query": "", "memory_query": "", "react": {"act": "none", "emotion": "confused"}}`
- qwen4: `{"web_query": "food poisoning symptoms what to do", "memory_query": "", "react": {"act": "tilt", "emotion": "confused"}}`

### late_context_partial-04 (exchange late_context_partial-04)
- live:  `{"web_query": "", "memory_query": "", "react": {"act": "none", "emotion": "confused"}}`
- qwen4: `{"web_query": "", "memory_query": "what Ryan wants the robot to read", "react": {"act": "tilt", "emotion": "confused"}}`

### late_context_partial-05 (exchange late_context_partial-05)
- live:  `{"web_query": "", "memory_query": "Slave the Spire Act 3 boss", "react": {"act": "tilt", "emotion": "surprised"}}`
- qwen4: `{"web_query": "Slay the Spire Act 3 boss", "memory_query": "", "react": {"act": "tilt", "emotion": "curious"}}`

### late_context_partial-10 (exchange late_context_partial-10)
- live:  `{"web_query": "Slight Ispire game rules", "memory_query": "the ball", "react": {"act": "tilt", "emotion": "confused"}}`
- qwen4: `{"web_query": "", "memory_query": "ball Slight Ispire game", "react": {"act": "tilt", "emotion": "confused"}}`

## thread_note: key agrees 2/12, exact 0/12

### thread_note-00 (exchange thread_note-00)
- live:  `{"on": "Halloween", "open": [], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "rest"}`
- qwen4: `{"on": "Halloween", "open": [], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "follow"}`

### thread_note-01 (exchange thread_note-01)
- live:  `{"on": "ratchet and bulldock", "open": [], "speakers": ["speaker_1", "someone", "Ryan"], "to_me": "yes", "role": "in", "move": "rest"}`
- qwen4: `{"on": "email and ratchet supplies", "open": [], "speakers": ["speaker_1", "someone", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`

### thread_note-02 (exchange thread_note-02)
- live:  `{"on": "Allison's stomach ache", "open": [{"kind": "asked", "cite": 19858, "what": "Is it anything serious?"}], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "ask"}`
- qwen4: `{"on": "Allison's stomachache", "open": [], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`

### thread_note-03 (exchange thread_note-03)
- live:  `{"on": "Friday / Guitar", "open": [{"kind": "asked", "cite": 24637, "what": "What's the mic for?"}], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "ask"}`
- qwen4: `{"on": "casual catch-up; robot mentioned a USB bin bug in its memory", "open": [{"kind": "asked", "cite": 24637, "what": "what the mic is for"}], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`

### thread_note-04 (exchange thread_note-04)
- live:  `{"on": "lost thread", "open": [{"kind": "asked", "cite": 30530, "what": "What were we on?"}], "speakers": ["speaker_1", "robot", "Ryan"], "to_me": "yes", "role": "in", "move": "ask"}`
- qwen4: `{"on": "unclear — lost thread, possibly related to waking Allison at two o'clock", "open": [{"kind": "asked", "cite": 30530, "what": "what the topic was"}], "speakers": ["speaker_1", "robot", "Ryan"], "to_me": "unclear", "role": "in", "move": "ask"}`

### thread_note-05 (exchange thread_note-05)
- live:  `{"on": "Slay the Spire game run", "open": [{"kind": "asked", "cite": 38524, "what": "what killed them in Act 3"}], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "ask"}`
- qwen4: `{"on": "Stylized game run last night", "open": [], "speakers": ["speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "rest"}`

### thread_note-07 (exchange thread_note-07)
- live:  `{"on": "John/Jon name search", "open": [{"kind": "owed_by_him", "cite": 43671, "what": "who he is"}], "speakers": ["speaker_1", "robot", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`
- qwen4: `{"on": "looking up a name (John/Jon)", "open": [], "speakers": ["speaker_1", "robot", "Ryan"], "to_me": "yes", "role": "in", "move": "rest"}`

### thread_note-08 (exchange thread_note-08)
- live:  `{"on": "curry types", "open": [{"kind": "asked", "cite": 45017, "what": "what would you try"}], "speakers": ["speaker_1", "someone", "robot", "Ryan"], "to_me": "yes", "role": "in", "move": "rest"}`
- qwen4: `{"on": "curry preferences", "open": [], "speakers": ["speaker_1", "someone", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`

### thread_note-10 (exchange thread_note-10)
- live:  `{"on": "the ball", "open": [{"kind": "asked", "cite": 47808, "what": "Was the ball something in the game, or something on the table while we played?"}], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "ask"}`
- qwen4: `{"on": "red box and ball mix-ups", "open": [{"kind": "asked", "cite": 47808, "what": "whether the ball was in-game or on the table"}], "speakers": ["robot", "speaker_1", "Ryan"], "to_me": "no", "role": "in", "move": "rest"}`

### thread_note-11 (exchange thread_note-11)
- live:  `{"on": "dinner", "open": [{"kind": "asked", "cite": 51037, "what": "what are you actually having"}], "speakers": ["robot", "someone", "speaker_1", "Ryan"], "to_me": "yes", "role": "in", "move": "ask"}`
- qwen4: `{"on": "dinner plans", "open": [{"kind": "asked", "cite": 51037, "what": "what Ryan is actually having for dinner"}], "speakers": ["robot", "someone", "speaker_1", "Ryan"], "to_me": "no", "role": "in", "move": "ask"}`

