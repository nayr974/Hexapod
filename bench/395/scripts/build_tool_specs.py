"""Rebuild the live brain's 23 tool specs from the worktree's own builders.

The prompt ring captures the messages but not the specs (prompt_views.tools_now
gives names only), and no route exposes them, so the specs are rebuilt from the
code at origin/main 790b7f02 with dummy dependencies (a spec is name +
description + parameters; no executor runs). Filtered to the names the live
registry reported at the fetch (live-prompt-gx10-1.json). Writes
bench/395/tool-specs.json. Run with the four src dirs on PYTHONPATH.
"""
import json, sys
from brain.tools.config import ToolsConfig
from brain.tools.families import build_core_families
from brain.tools import rest as _rest
from brain.integrations import home_assistant as ha, roon, briefing

live = json.load(open(sys.argv[1]))['prompt']['tools']['names']
cfg = ToolsConfig()
tools = []
for fam, ts in build_core_families(cfg).items():
    tools += ts
tools += _rest.build(lambda: None)
tools += ha.build_family(object())
tools += roon.build_transport(object(), 'x', object())
tools += briefing.build_tools(object())
by = {}
for t in tools:
    by.setdefault(t.name, t)
specs = [by[n].spec() for n in sorted(live) if n in by]
missing = sorted(set(live) - set(by))
extra = sorted(set(by) - set(live))
json.dump(specs, open(sys.argv[2], 'w'), indent=1)
print('built', len(specs), 'of', len(live), 'missing', missing, 'not-live', extra)
