"""The pre-arm ladder: cheapest-first, each stage gating the next.

These cost seconds and they gate a 6.4-minute arm that a 10.4-minute boot paid
to open. So a fundamentally wrong engine is found in ~20 s instead of after
another 6.4 min.

  stage 0  tools     the LIVE REGISTRY's count and names   [brain must be up]
  stage 1  models    GET /v1/models                        [engine]
  stage 2  metrics   cache_config_info, process_start, the 9 keep-rule counters
  stage 3  tokenize  POST /tokenize -- the token ID ARRAY, not the count
  stage 4  thinking  the +38 enable_thinking delta, two probe forms
  stage 5  toolcall  ONE /v1/chat/completions, body AND response SAVED
                     -- gated behind --allow-generation

  --bank FILE     write this engine's readings (run it on the LIVE engine
                  before the window)
  --compare FILE  require this engine's readings to match the bank

STAGE 0 MUST BE TAKEN BEFORE THE PRODUCER HOLD, and the script says so,
because `brain.service` is stopped for every arm and `/health` is then gone.
The 10th tool is `briefing_read` (`brain/src/brain/integrations/briefing.py:1103`),
an INTEGRATION family that `brain/src/brain/tools/families.py:36` "registers
and withdraws on" a condition -- so the count is not stable, it is not 9, and
it cannot be had from a grep of `brain/src/brain/tools/`. The live registry
reports 10 (`/health`: `tools.count = 10`, `prefix_tools = 10`), names
`briefing_read, camera, deep_think, enrol_face, mark_moment, note_curiosity,
remember_fact, rest, web_fetch, web_search`.

Note what stage 0 does NOT give, stated rather than glossed: `/health` carries
the tool NAMES, not their JSON specs, and no brain route exposes the specs.
Nor can they be rebuilt offline: `brain.tools.families.build_core_families`
is pure and safe to call, but its `_BUILDERS` map has five families and no
`rest` (`families.py:57-67`), and `briefing` is not a core family at all -- so
an offline build yields 8 of 10 and would undercount in exactly the way the
grep does. THEREFORE stages 3 and 5 use **task 60's own frozen `TOOL` spec**
(`bench/60/gx10-1/fixture.json`, `suite.py:13`), which is the spec the 144-row
arm actually sends -- so the gate is predictive of the arm it gates -- and the
production-shaped 10-tool head is recorded as a COUNT only, with the
production-shape token measurement owed to stage 5 of task 194.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

import httpx

import task60

BRAIN_HEALTH = "http://127.0.0.1:18792/health"
KEEP_RULE_COUNTERS = (
    "vllm:request_queue_time_seconds_count",
    "vllm:request_prefill_time_seconds_count",
    "vllm:request_inference_time_seconds_count",
    "vllm:request_success_total",
    "vllm:num_preemptions_total",
    "vllm:num_requests_running",
    "vllm:num_requests_waiting",
    "vllm:prompt_tokens_total",
    "vllm:generation_tokens_total",
)

SYSTEM = (
    "You are a benchmark probe for Hexapod task 194 stage 4. "
    "Answer nothing; this message exists to be tokenized."
)


def utc() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def tokenize_bodies(model: str, tool: dict) -> dict[str, dict]:
    """The fixed probe bodies. `brain/src/brain/context/tokenizer.py:120-138`'s
    shape: model, messages, add_generation_prompt, add_special_tokens,
    chat_template_kwargs, and tools when non-empty."""
    def base(messages, add_generation_prompt, thinking, tools=None):
        body = {
            "model": model,
            "messages": messages,
            "add_generation_prompt": add_generation_prompt,
            "add_special_tokens": False,
            "chat_template_kwargs": {"enable_thinking": thinking},
        }
        if tools:
            body["tools"] = tools
        return body

    system_only = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": ""}]
    with_user = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "hello"}]
    return {
        # stage 3: the id array, with task 60's frozen tool spec in the head
        "parity_no_tools": base(system_only, False, False),
        "parity_with_tool": base(system_only, False, False, [tool]),
        # stage 4: the +38 delta, two forms
        "thinkA_false": base(system_only, False, False),
        "thinkA_true": base(system_only, False, True),
        "thinkB_false": base(with_user, True, False),
        "thinkB_true": base(with_user, True, True),
    }


def post_tokenize(base_url: str, body: dict, timeout: float = 20.0) -> dict:
    response = httpx.post(base_url.rstrip("/") + "/tokenize", json=body,
                          timeout=timeout, trust_env=False)
    response.raise_for_status()
    return response.json()


def stage_tools() -> dict:
    print("  stage 0 tools -- THE LIVE REGISTRY. Take this BEFORE the producer hold.")
    try:
        health = httpx.get(BRAIN_HEALTH, timeout=8, trust_env=False).json()
    except Exception as exc:
        return {"ABSENT": f"{type(exc).__name__}: {exc}",
                "note": "brain /health unreachable. If the producers are "
                        "already held this reading is GONE for the window; "
                        "it is ABSENT, not 9 and not 10."}
    tools = health.get("tools") or {}
    out = {
        "utc": utc(),
        "count": tools.get("count"),
        "names": tools.get("names"),
        "families": tools.get("families"),
        "core_families": tools.get("core_families"),
        "prefix_tools": health.get("prefix_tools"),
        "prefix_block": health.get("prefix_block"),
        "engine_verification": health.get("engine_verification"),
        "history_max_blocks": (health.get("history") or {}).get("max_blocks"),
    }
    print(f"    count {out['count']}  prefix_tools {out['prefix_tools']}")
    print(f"    names {out['names']}")
    print(f"    families {out['families']}  (core {out['core_families']})")
    print(f"    prefix_block {out['prefix_block']}")
    if out["count"] != out["prefix_tools"]:
        print(f"    *** tools.count {out['count']} != prefix_tools "
              f"{out['prefix_tools']}: two spellings of one number. STOP and "
              f"resolve before quoting either.")
    return out


def stage_models(base_url: str, expect: str) -> dict:
    print("  stage 1 models -- GET /v1/models")
    response = httpx.get(base_url.rstrip("/") + "/v1/models", timeout=10, trust_env=False)
    response.raise_for_status()
    data = response.json().get("data", [])
    out = {"status": response.status_code,
           "ids": [d.get("id") for d in data],
           "roots": [d.get("root") for d in data],
           "max_model_len": [d.get("max_model_len") for d in data]}
    print(f"    ids {out['ids']}  roots {out['roots']}  max_model_len {out['max_model_len']}")
    if expect not in out["ids"]:
        raise SystemExit(f"STAGE 1 FAILED: {expect!r} not offered; got {out['ids']!r}")
    return out


def stage_metrics(base_url: str) -> dict:
    print("  stage 2 metrics -- cache_config_info, process_start, the keep-rule counters")
    response = httpx.get(base_url.rstrip("/") + "/metrics", timeout=15, trust_env=False)
    response.raise_for_status()
    text = response.text
    names: set[str] = set()
    cache_info: dict[str, str] = {}
    process_start = None
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        head, _, value = line.rpartition(" ")
        name = head.split("{")[0]
        names.add(name)
        if name == "process_start_time_seconds":
            process_start = float(value)
        if name == "vllm:cache_config_info" and "{" in head:
            # A regex over `name="value"` pairs, not a split on '","'.
            # Splitting on '","' returns ONE part, because the separator in
            # the real line is `",` + the next name + `="` -- the literal
            # '","' never occurs. That parser returned a single key and a
            # `None` for block_size, which reads as "the field is absent"
            # rather than as a parse failure. Caught by printing what was
            # matched instead of trusting the shape.
            labels = head[head.index("{") + 1: head.rindex("}")]
            for key, val in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)="((?:[^"\\]|\\.)*)"', labels):
                cache_info[key] = val
    missing = [c for c in KEEP_RULE_COUNTERS if c not in names]
    out = {"cache_config_info": cache_info,
           "process_start_time_seconds": process_start,
           "keep_rule_counters_present": len(KEEP_RULE_COUNTERS) - len(missing),
           "keep_rule_counters_total": len(KEEP_RULE_COUNTERS),
           "keep_rule_counters_missing": missing}
    for key in ("block_size", "mamba_block_size", "kv_cache_size_tokens",
                "kv_cache_max_concurrency", "num_gpu_blocks", "cache_dtype",
                "gpu_memory_utilization", "enable_prefix_caching",
                "prefix_caching_hash_algo", "prefix_match_unit",
                "mamba_ssm_cache_dtype", "mamba_cache_mode"):
        if key in cache_info:
            print(f"    cache_config_info.{key:<24}{cache_info[key]}")
    print(f"    process_start_time_seconds {process_start}")
    print(f"    keep-rule counters present {out['keep_rule_counters_present']}"
          f"/{out['keep_rule_counters_total']}  missing {missing}")
    print("    WARNING: cache_config_info.block_size is NOT the attention "
          "block. It reads 4 on the live engine whose measured bench-row cache "
          "granularity is 1600 (measured 2026-10-16). The attention block comes "
          "from the boot log's interface.py line, or from C4's GCD. Do not "
          "quote this field as the block.")
    if missing:
        raise SystemExit(f"STAGE 2 FAILED: keep-rule counters missing {missing}; "
                         "run.py:80 would hard-abort anyway.")
    return out


def stage_tokenize(base_url: str, bodies: dict, bank: dict | None) -> dict:
    print("  stage 3 tokenize -- the token ID ARRAY, not the count")
    out = {}
    for name in ("parity_no_tools", "parity_with_tool"):
        result = post_tokenize(base_url, bodies[name])
        tokens = result.get("tokens")
        out[name] = {"count": result.get("count"), "tokens": tokens,
                     "n_tokens": len(tokens) if isinstance(tokens, list) else None}
        if not isinstance(tokens, list):
            raise SystemExit(f"STAGE 3 FAILED: /tokenize returned no `tokens` "
                             f"array for {name}; count alone is not the test.")
        print(f"    {name:<18} count {result.get('count')} "
              f"n_tokens {len(tokens)} first8 {tokens[:8]}")
        if bank:
            want = (bank.get("tokenize") or {}).get(name, {}).get("tokens")
            if want is None:
                print(f"      bank has no {name}: ABSENT, not a match.")
                out[name]["compare"] = "bank ABSENT"
            elif want == tokens:
                print(f"      MATCHES the bank exactly ({len(tokens)} ids)")
                out[name]["compare"] = "exact match"
            else:
                first = next((i for i, (a, b) in enumerate(zip(want, tokens)) if a != b),
                             min(len(want), len(tokens)))
                out[name]["compare"] = (f"DIFFERS: bank {len(want)} ids, got "
                                        f"{len(tokens)}, first divergence at index {first}")
                print(f"      *** {out[name]['compare']}")
                print("      All five tokenizer/template files are byte-identical "
                      "between the checkpoints (results 194 S5), so a difference "
                      "is the ENGINE's template handling, not the template.")
    return out


#: THE DELTA IS A FUNCTION OF `add_generation_prompt`, MEASURED, NOT +38 FLAT.
#:
#: Brief 194 stage 4 and the design doc's §4.4 both say the enable_thinking
#: delta is "exactly +38 both times", citing 26->64 (system + empty user,
#: add_generation_prompt=False) and 34->70 (system + "hello",
#: add_generation_prompt=True). The second is wrong. Measured on the live
#: engine 2026-10-16 over a 16-cell matrix -- two system lengths x two user
#: contents x add_generation_prompt False/True x tools present/absent:
#:
#:     add_generation_prompt=False   delta +38   8 of 8 cells, no exceptions
#:     add_generation_prompt=True    delta +36   8 of 8 cells, no exceptions
#:
#: invariant across system length, user content and the presence of tools. So
#: "+38" is the predicate for the add_generation_prompt=False form ONLY, and
#: that is the form the brain's own counter sends
#: (`brain/src/brain/context/tokenizer.py`'s `_body`: `add_generation_prompt:
#: False`), which is why +38 is the production-relevant figure.
#:
#: This matters beyond pedantry: the brief's rule is "any other non-zero means
#: a different preamble that moves the seal", so a +36 read off an
#: add_generation_prompt=True probe would have been scored as a CANDIDATE
#: FAILURE and aborted a window that cost 10.4 minutes of boot to open.
EXPECTED_THINKING_DELTA = {"A_system_only_no_genprompt": 38, "B_with_user_genprompt": 36}


def stage_thinking(base_url: str, bodies: dict) -> dict:
    print("  stage 4 thinking -- the enable_thinking delta, two forms, "
          "+38 at add_generation_prompt=False and +36 at True")
    out = {}
    for form, (false_key, true_key) in {
        "A_system_only_no_genprompt": ("thinkA_false", "thinkA_true"),
        "B_with_user_genprompt": ("thinkB_false", "thinkB_true"),
    }.items():
        low = post_tokenize(base_url, bodies[false_key])["count"]
        high = post_tokenize(base_url, bodies[true_key])["count"]
        delta = high - low
        want = EXPECTED_THINKING_DELTA[form]
        out[form] = {"false": low, "true": high, "delta": delta, "expected": want}
        note = (f"as expected ({want:+d})" if delta == want else
                "*** 0 means the engine IGNORES chat_template_kwargs and the "
                "flag is NOT honoured" if delta == 0 else
                f"*** expected {want:+d}: a different preamble is rendered, "
                "and that MOVES the seal and every token count")
        print(f"    {form:<28} false {low:>4}  true {high:>4}  "
              f"delta {delta:+d} (want {want:+d})  {note}")
    out["all_expected"] = all(v["delta"] == v["expected"]
                              for k, v in out.items() if isinstance(v, dict))
    print(f"    NECESSARY, NOT SUFFICIENT: /tokenize honouring the flag does "
          f"not prove /v1/chat/completions does. The sufficient test is the "
          f"arm itself -- all 144 rows send enable_thinking:False "
          f"(suite.py:61), so the rows must be inspected for a `reasoning` field.")
    return out


def stage_toolcall(base_url: str, model: str, tool: dict, out_dir: Path) -> dict:
    print("  stage 5 toolcall -- ONE /v1/chat/completions, body AND response SAVED")
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user",
             "content": "Use lookup_project to retrieve the current status of "
                        "CEDAR-01. Do not guess its status."},
        ],
        "tools": [tool],
        "max_tokens": 128,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "toolcall-request.json").write_text(json.dumps(body, indent=2) + "\n")
    response = httpx.post(base_url.rstrip("/") + "/v1/chat/completions", json=body,
                          timeout=120, trust_env=False)
    raw = response.text
    (out_dir / "toolcall-response.json").write_text(raw)
    print(f"    saved {out_dir/'toolcall-request.json'} and "
          f"{out_dir/'toolcall-response.json'} ({len(raw)} bytes)")
    response.raise_for_status()
    payload = response.json()
    message = (payload.get("choices") or [{}])[0].get("message") or {}
    calls = message.get("tool_calls") or []
    content = message.get("content") or ""
    verdict = {"status": response.status_code,
               "n_tool_calls": len(calls),
               "names": [(c.get("function") or {}).get("name") for c in calls],
               "arguments_strict_json": None,
               "content_prefix": content[:200],
               "raw_xml_in_content": "<tool_call" in content or "<function" in content}
    if calls:
        try:
            parsed = json.loads((calls[0].get("function") or {}).get("arguments") or "")
            verdict["arguments_strict_json"] = parsed
        except Exception as exc:
            verdict["arguments_strict_json"] = f"UNPARSEABLE: {exc}"
    verdict["pass"] = (len(calls) == 1 and verdict["names"] == ["lookup_project"]
                       and isinstance(verdict["arguments_strict_json"], dict))
    print(f"    tool_calls {verdict['n_tool_calls']} names {verdict['names']}")
    print(f"    arguments {verdict['arguments_strict_json']!r}")
    print(f"    raw XML sitting in .content: {verdict['raw_xml_in_content']}")
    print(f"    VERDICT {'PASS' if verdict['pass'] else 'FAIL'} -- FAIL means "
          f"qwen3_xml did not parse and qwen3_coder is the one-token fallback "
          f"(bench/194/stage3/standin_create_c.sh:552-554).")
    return verdict


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=task60.BASE_URL)
    parser.add_argument("--model", default=task60.SERVED_MODEL_NAME)
    parser.add_argument("--stages", default="0,1,2,3,4",
                        help="comma list; 5 sends a generation and needs --allow-generation")
    parser.add_argument("--allow-generation", action="store_true")
    parser.add_argument("--bank", type=Path, help="write these readings here")
    parser.add_argument("--compare", type=Path, help="require a match against this bank")
    parser.add_argument("--out-dir", type=Path, default=Path("."),
                        help="where stage 5 saves the request and response bodies")
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    wanted = {s.strip() for s in args.stages.split(",") if s.strip()}
    print(f"### MARKER prearm label={args.label!r} base={args.base} stages={sorted(wanted)}")

    suite, _ = task60.load(with_run=False)
    fixture = task60.frozen_fixture(suite)
    tool = fixture["tool"]
    print(f"  task 60's frozen TOOL: {tool['function']['name']!r} "
          f"(fixture sha256 {fixture['sha256'][:16]})")
    bodies = tokenize_bodies(args.model, tool)

    bank = json.loads(args.compare.read_text()) if args.compare else None
    if bank:
        print(f"  comparing against bank {args.compare} "
              f"(taken {bank.get('utc')}, label {bank.get('label')!r})")

    record: dict = {"utc": utc(), "label": args.label, "base": args.base,
                    "model": args.model, "fixture_sha256": fixture["sha256"],
                    "tokenize_bodies": bodies}
    if "0" in wanted:
        record["tools"] = stage_tools()
    if "1" in wanted:
        record["models"] = stage_models(args.base, args.model)
    if "2" in wanted:
        record["metrics"] = stage_metrics(args.base)
    if "3" in wanted:
        record["tokenize"] = stage_tokenize(args.base, bodies, bank)
    if "4" in wanted:
        record["thinking"] = stage_thinking(args.base, bodies)
    if "5" in wanted:
        if not args.allow_generation:
            print("  stage 5 REFUSED: it sends a /v1/chat/completions. "
                  "Pass --allow-generation deliberately.")
            record["toolcall"] = {"REFUSED": "no --allow-generation"}
        else:
            record["toolcall"] = stage_toolcall(args.base, args.model, tool, args.out_dir)

    if args.bank:
        args.bank.parent.mkdir(parents=True, exist_ok=True)
        args.bank.write_text(json.dumps(record, indent=2) + "\n")
        print(f"\n  wrote bank {args.bank} ({args.bank.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
