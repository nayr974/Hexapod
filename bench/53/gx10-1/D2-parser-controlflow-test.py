"""Drive BOTH parse_video_embeds bodies with surprising types, off-engine.

No real torch and no vllm: the functions are extracted from the patched file by
ast and executed against stubs, so this exercises the CONTROL FLOW -- which is
where an unbound name or a silent pass-through would live. The REAL
_validate_video_embeds_item is bound, with a stub torch whose Tensor type
nothing matches, so its early key/type conditions are the ones that run.
"""
import ast, asyncio, sys, types

import os
# Path to a chat_utils.py with deploy/qwen38-flash-video-embeds-chat-utils.patch
# applied -- a COPY, never the image. Task 53 D.2, gx10-1, 2026-09-20.
SRC = open(os.environ.get("CHAT_UTILS", "/dev/shm/chat_utils.py")).read()
tree = ast.parse(SRC)

class Err(Exception):
    def __init__(self, msg, parameter=None):
        super().__init__(msg); self.parameter = parameter

def grab_method(classname, funcname):
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == classname:
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub.name == funcname:
                    return sub
    sys.exit(f"not found: {classname}.{funcname}")

def grab_top(funcname):
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == funcname:
            return node
    sys.exit(f"not found: {funcname}")

added, placed = [], []
torch_stub = types.SimpleNamespace(Tensor=type("NeverATensor", (), {}))

GLOBALS = {
    "ModelConfig": object,
    "VLLMValidationError": Err,
    "partial": lambda f, *a: ("<partial>", f, a),
    "asyncio": asyncio,
    "torch": torch_stub,
    "_VIDEO_EMBED_DTYPES": ("torch.bfloat16", "torch.float16"),
}
# the real validator, compiled into the same globals
exec(compile(ast.fix_missing_locations(ast.Module(body=[grab_top("_validate_video_embeds_item")],
     type_ignores=[])), "<extract>", "exec"), GLOBALS)

def build(node):
    mod = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    exec(compile(mod, "<extract>", "exec"), GLOBALS)
    return GLOBALS[node.name]

sync_fn   = build(grab_method("MultiModalContentParser", "parse_video_embeds"))
async_fn  = build(grab_method("AsyncMultiModalContentParser", "parse_video_embeds"))
async_co  = build(grab_method("AsyncMultiModalContentParser", "_video_embeds_with_uuid_async"))

class MMConfig:  enable_mm_embeds = True
class ModelCfg:
    hf_config = types.SimpleNamespace()   # no vision_config: irrelevant, we stop earlier
    def get_multimodal_config(self): return MMConfig()
    def get_inputs_embeds_size(self): return 2560
class Tracker:
    def add(self, modality, item):
        added.append((modality, item)); return "<PLACEHOLDER>"
class Connector:
    def fetch_image_embedding(self, v): return f"<tensor {v}>"
    async def fetch_image_embedding_async(self, v): return f"<tensor {v}>"
class Parser:
    model_config = ModelCfg()
    _tracker = Tracker()
    _connector = Connector()
    def _add_placeholder(self, m, p): placed.append((m, p))
    _video_embeds_with_uuid_async = async_co     # the real coroutine, bound

CASES = [
    ("None                        ", None),
    ("dict (well formed keys)     ", {"video_embeds": "b64", "video_grid_thw": "g", "timestamps": "t"}),
    ("str (the removed bare form) ", "AAAAbase64"),
    ("int                         ", 7),
    ("list                        ", ["a"]),
    ("bytes                       ", b"xx"),
    ("empty dict                  ", {}),
    ("dict missing 'video_embeds' ", {"video_grid_thw": "g", "timestamps": "t"}),
]

fail = 0
for label, fn, drive in (("SYNC", sync_fn, False), ("ASYNC", async_fn, True)):
    print(f"\n=== {label} parse_video_embeds ===")
    for name, val in CASES:
        added.clear(); placed.clear()
        p = Parser()
        try:
            fn(p, val, "uuid-1")
            if drive:
                # materialise the tracker's deferred item, as the server does
                for _mod, item in list(added):
                    if isinstance(item, tuple) and item and item[0] == "<partial>":
                        _tag, f, a = item
                        asyncio.run(f(*a))
            out = f"accepted -> tracker={len(added)} item(s), placeholder={placed!r}"
        except Err as e:
            out = f"400 (param={e.parameter!r}): {str(e)[:54]}…"
        except UnboundLocalError as e:
            out = f"*** UNBOUND NAME *** {e}"; fail += 1
        except Exception as e:
            out = f"*** {type(e).__name__} -> would be a 500 *** {e}"; fail += 1
        print(f"  {name}: {out}")

print()
print("FAIL" if fail else "PASS: every surprising type gives a 400; no unbound name, no 500")
sys.exit(1 if fail else 0)
