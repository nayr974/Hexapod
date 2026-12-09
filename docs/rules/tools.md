# Tools: the live registry

The robot's core tools as the brain registers them: name, the line the model is given, timeout, callers.
Section 0 is printed by `tools/tool_inventory.py --write` and held equal to the code by `tests/test_401_tool_inventory.py`.

## 0. The live registry

<!-- tool-inventory:begin -->
| Tool | What the model is told (first sentence) | Timeout | Called on | Brief |
|---|---|---|---|---|
| `camera` | Look through the robot's eyes: take one frame from the camera now and return a detailed description of what is in it -- every person and what they are doing, the objects and where they sit, any readable text, the setting and the light. | 36 s | voice turn, inner life | - |
| `deep_think` | Think a hard question through properly: one slow, deliberate pass with reasoning switched on and room to use it. | 215 s | voice turn | - |
| `enrol_face` | Registers the face currently in view under a name. | 10 s | voice turn | - |
| `recall_memory` | Search your own memory on purpose, when the automatic recall has not already given you what you need. | 10 s | voice turn, inner life | - |
| `remember_fact` | Remember one durable fact about a person -- who they are, what they like, how they are related to someone, something true of them that will still be true tomorrow. | 5 s | voice turn | - |
| `forget_fact` | Take back a fact you were told that is wrong or no longer true, or a question or note of your own that sits on someone's page, when he says 'forget that', 'remove that', 'take that off her page', 'that's wrong' or 'that's not true any more'. | 5 s | voice turn | - |
| `mark_moment` | Mark this moment as one worth remembering -- something happened that you want to be able to look back on. | 5 s | voice turn | - |
| `note_curiosity` | Note a question you actually want the answer to and cannot answer now -- something you would chase up later, not a rhetorical one. | 5 s | voice turn | - |
| `think_over` | Keep something he asked you to think over, mull, look into, work out or get back to him on over time -- a long-tail ask, not a question to answer now (a fact you can give now, give now). | 5 s | voice turn | - |
| `start_project` | Take something on as a project of your own because he has just handed it to you ("take this on", "make that a project", "spend some time on X and show me"). | 5 s | voice turn | - |
| `on_my_mind` | Reads what is on your own mind, in full: the open questions you are holding, your goals with their last step, and what you looked into and found. | 5 s | voice turn, inner life | - |
| `intend` | Keep a plan of your own for the next good opening: when one of the listed things happens, do one act (look, say, tell, ask, play or search). | 5 s | voice turn | - |
| `task` | Schedule, change, remove or list a task with a time: a reminder or a recurring thing to do, at his request ('remind me Thursday at three to call the vet', 'make it eight') or for yourself. | 5 s | voice turn | - |
| `web_fetch` | Fetch a web page and return its text. | 12 s | voice turn, inner life | - |
| `web_search` | Search the web and get back the top results, each a title, a short summary and a link. | 19.5 s | voice turn, inner life | - |

Core families only, at `ToolsConfig()` defaults. The integrations (`home_assistant`, `roon`, `briefing`) register while reachable and are not listed. A voice turn is any turn somebody asked for; the inner life is a turn the robot started itself, where `ToolRegistry.execute` runs only read-only tools; the nightly runs no tool loop. Printed by `tools/tool_inventory.py --write`; `tests/test_401_tool_inventory.py` holds it equal to the registry.
<!-- tool-inventory:end -->
