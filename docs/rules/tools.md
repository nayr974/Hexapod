# Tools: the live registry

The robot's tools, as the brain registers them. Until brief 401 lands this file is a
placeholder; 401 fills the section below from `tools/tool_inventory.py` (name, the one line the
model is given, timeout, who may call it, the brief that built it) and a test under `tests/`
holds it equal to the code, so a tool added without the doc fails `make test`. `recall_memory`
(brief 254, `brain/src/brain/tools/memory.py`) is among them. The old app's sixteen tools, the
2026-09-06 extraction this file used to hold, are `archive/tools-rrrobot-2026-09-06.md`.

## 0. The live registry

<!-- tool-inventory:begin -->
(401 prints the table here.)
<!-- tool-inventory:end -->
