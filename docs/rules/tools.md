# Tools: the live registry

The robot's tools, as the brain registers them. Until brief 401 lands this file is a
placeholder; 401 fills the section below from `tools/tool_inventory.py` (name, the one line the
model is given, timeout, who may call it, the brief that built it) and a test under `tests/`
holds it equal to the code, so a tool added without the doc fails `make test`. `recall_memory`
(brief 254, `brain/src/brain/tools/memory.py`) is among them. The old app's sixteen tools, the
2026-09-06 extraction this file used to hold, are `archive/tools-rrrobot-2026-09-06.md`.

## 0. The live registry

<!-- tool-inventory:begin -->
| Tool | What the model is told (first sentence) | Timeout | Called on | Brief |
|---|---|---|---|---|
| `camera` | Look through the robot's eyes: take one frame from the camera now and return a detailed description of what is in it -- every person and what they are doing, the objects and where they sit, any readable text, the setting and the light. | 32 s | voice turn, inner life | - |
| `deep_think` | Think a hard question through properly: one slow, deliberate pass with reasoning switched on and room to use it. | 215 s | voice turn | - |
| `enrol_face` | Registers the face currently in view under a name. | 10 s | voice turn | - |
| `recall_memory` | Search your own memory on purpose, when the automatic recall has not already given you what you need. | 10 s | voice turn, inner life | - |
| `remember_fact` | Remember one durable fact about a person -- who they are, what they like, how they are related to someone, something true of them that will still be true tomorrow. | 5 s | voice turn | - |
| `mark_moment` | Mark this moment as one worth remembering -- something happened that you want to be able to look back on. | 5 s | voice turn | - |
| `note_curiosity` | Note a question you actually want the answer to and cannot answer now -- something you would chase up later, not a rhetorical one. | 5 s | voice turn | - |
| `web_fetch` | Fetch a web page and return its text. | 12 s | voice turn, inner life | - |
| `web_search` | Search the web and get back the top results, each a title, a short summary and a link. | 12 s | voice turn, inner life | - |

Core families only, at `ToolsConfig()` defaults. The integrations (`home_assistant`, `roon`, `briefing`) register while reachable and are not listed. A voice turn is any turn somebody asked for; the inner life is a turn the robot started itself, where `ToolRegistry.execute` runs only read-only tools; the nightly runs no tool loop. Printed by `tools/tool_inventory.py --write`; `tests/test_401_tool_inventory.py` holds it equal to the registry.
<!-- tool-inventory:end -->
