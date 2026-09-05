#!/usr/bin/env python3
"""Offline validation of bench/03/loadgen.py: a stub httpx, no socket.

Confirms, without a server:
  1. per-stream routing (--route) as it reaches the wire,
  2. fixed-schedule period scheduling per stream (--ambient/scene/floor-period),
  3. uncached_tokens in every record and in per_stream,
  4. reply caps and the tail size actually sent,
  5. --align-prefix padding against a fake /tokenize, including overshoot,
     the messages -> prompt form fallback, and the refuse-to-run failure path.

  /home/ryan/venvs/vllm/bin/python bench/03/stub_check.py

No server, no socket, no httpx: sys.modules["httpx"] is replaced by a stub
that records every request body and answers from a table. Run directories go
to a fresh temp dir, never under bench/03/runs.
"""
import asyncio, importlib.util, json, os, shutil, sys, tempfile, types

REPO = "/home/ryan/Repos/Hexapod"
OUT = tempfile.mkdtemp(prefix="loadgen03-stub-")


def load_module():
    """A fresh import of loadgen.py each time (the prefix is module state)."""
    for k in [k for k in sys.modules if k == "lg03"]:
        del sys.modules[k]
    spec = importlib.util.spec_from_file_location(
        "lg03", os.path.join(REPO, "bench", "03", "loadgen.py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules["lg03"] = m
    spec.loader.exec_module(m)
    return m


# ---------------------------------------------------------------- stub httpx
class Resp:
    def __init__(self, status=200, lines=(), payload=None, text=""):
        self.status_code = status
        self._lines = list(lines)
        self._payload = payload
        self.text = text

    def json(self):
        return self._payload

    async def aread(self):
        return b"stub"

    async def aiter_lines(self):
        for ln in self._lines:
            await asyncio.sleep(0)
            yield ln

    def raise_for_status(self):
        if self.status_code != 200:
            raise RuntimeError(f"http {self.status_code}")


class StreamCtx:
    def __init__(self, resp):
        self.resp = resp

    async def __aenter__(self):
        return self.resp

    async def __aexit__(self, *a):
        return False


class StubClient:
    """Records every chat body; answers /metrics and /tokenize."""

    def __init__(self, log, tokenize, **kw):
        self.log = log
        self.tokenize = tokenize

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def stream(self, method, url, json=None, headers=None, timeout=None):
        self.log["chat"].append((url, json))
        pt = 12000 + 100 * len(self.log["chat"])
        ct = 11200
        usage = {"usage": {"prompt_tokens": pt, "completion_tokens": 5,
                           "prompt_tokens_details": {"cached_tokens": ct}}}
        lines = [
            'data: {"choices":[{"delta":{"role":"assistant"}}]}',
            'data: {"choices":[{"delta":{"content":"hi"}}]}',
            "data: " + __import__("json").dumps(usage),
            "data: [DONE]",
        ]
        return StreamCtx(Resp(200, lines))

    async def get(self, url, timeout=None):
        self.log["metrics"].append(url)
        return Resp(200, text="vllm:prefix_cache_hits_total 5\n"
                              "vllm:prefix_cache_queries_total 10\n")

    async def post(self, url, json=None, headers=None, timeout=None):
        self.log["tokenize"].append((url, sorted(json)))
        return self.tokenize(url, json)


def install_httpx(log, tokenize):
    m = types.ModuleType("httpx")
    m.Limits = lambda **kw: None
    m.AsyncClient = lambda **kw: StubClient(log, tokenize)
    sys.modules["httpx"] = m
    return log


# ------------------------------------------------------------------ helpers
def run(argv, tokenize=None):
    log = {"chat": [], "metrics": [], "tokenize": []}
    install_httpx(log, tokenize or (lambda u, b: Resp(404)))
    lg = load_module()
    args = lg.parse_args(argv)
    gen = lg.LoadGen(args)
    rc = asyncio.run(gen.run())
    return rc, gen, log, lg


def records(d):
    with open(os.path.join(d, "requests.jsonl")) as fh:
        return [json.loads(x) for x in fh if x.strip()]


FAILS = []


def check(label, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + label
          + (f"   [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(label)


print(f"stub run directories: {OUT}")

# ============================================================= 1. routing +
#                                       periods + caps + uncached_tokens
print("\n[1] routing, periods, caps, tail, uncached_tokens "
      "(--route ambient=a scene=a floor=b)")
d1 = os.path.join(OUT, "route")
rc, gen, log, lg = run([
    "--model", "tier-a", "--tier-b-base-url", "http://127.0.0.1:8004/v1",
    "--tier-b-model", "tier-b",
    "--route", "ambient=a", "--route", "scene=a", "--route", "floor=b",
    "--ambient-period", "2", "--scene-period", "3", "--floor-period", "5",
    "--ambient-max-tokens", "24", "--scene-max-tokens", "40",
    "--interactive-tail-tokens", "500",
    "--duration", "12", "--warmup", "0", "--out", d1])
recs = records(d1)
by = {}
for r in recs:
    by.setdefault(r["stream"], []).append(r)
check("exit 0", rc == 0)
check("ambient -> tier-a", {r["target"] for r in by["ambient"]} == {"tier-a"},
      str({r["target"] for r in by["ambient"]}))
check("scene -> tier-a", {r["target"] for r in by["scene"]} == {"tier-a"})
check("floor -> tier-b", {r["target"] for r in by["floor"]} == {"tier-b"},
      str({r["target"] for r in by["floor"]}))
check("interactive -> tier-a",
      {r["target"] for r in by["interactive"]} == {"tier-a"})
check("floor body went to Tier B's URL",
      all(u.startswith("http://127.0.0.1:8004") for u, b in log["chat"]
          if b["model"] == "tier-b"))
n = {k: len(v) for k, v in by.items()}
check("fire counts: ambient 6 / scene 4 / floor 2 / interactive 1 in 12 s",
      n == {"interactive": 1, "ambient": 6, "scene": 4, "floor": 2}, str(n))
amb_t = [r["t_rel_s"] for r in by["ambient"]]
check("ambient fires on a 2 s fixed schedule",
      all(abs(t - 2.0 * i) < 0.25 for i, t in enumerate(sorted(amb_t))),
      str(sorted(amb_t)))
flo_t = sorted(r["t_rel_s"] for r in by["floor"])
check("floor keeps the +2 s offset and a 5 s period",
      abs(flo_t[0] - 2.0) < 0.25 and abs(flo_t[1] - 7.0) < 0.25, str(flo_t))
caps = {b["model"] + "/" + str(b["max_tokens"]) for u, b in log["chat"]}
mt = {}
for u, b in log["chat"]:
    mt[b["max_tokens"]] = mt.get(b["max_tokens"], 0) + 1
check("reply caps sent: 150 interactive, 24 ambient/floor, 40 scene",
      sorted(mt) == [24, 40, 150], str(mt))
check("uncached_tokens on every completed record",
      all(r["uncached_tokens"] == r["prompt_tokens"] - r["cached_tokens"]
          for r in recs), str(recs[0]["uncached_tokens"]))
s1 = json.load(open(os.path.join(d1, "summary.json")))
check("summary per_stream carries uncached_tokens_p50",
      s1["per_stream"]["interactive"]["uncached_tokens_p50"] is not None)
cfg = s1["config"]
check("config records routing", cfg["routing"] == {
    "interactive": "tier-a", "ambient": "tier-a", "scene": "tier-a",
    "floor": "tier-b"}, str(cfg["routing"]))
check("config records route flags, periods, caps, tail, align",
      cfg["route_flags"] == ["ambient=a", "scene=a", "floor=b"]
      and cfg["cadence_s"] == {"interactive": 30.0, "ambient": 2.0,
                               "scene": 3.0, "floor": 5.0,
                               "floor_offset": 2.0}
      and cfg["max_tokens"] == {"interactive": 150, "ambient": 24,
                                "scene": 40, "floor": 24}
      and cfg["interactive_tail_tokens"] == 500
      and cfg["align_prefix"] is None,
      json.dumps({k: cfg[k] for k in ("route_flags", "cadence_s", "max_tokens",
                                      "interactive_tail_tokens",
                                      "align_prefix")}))
tail = s1["prompt_sizes"]["interactive_volatile_tail"]
check("tail scaled: ~500 tok, nominal 500",
      tail["nominal_tokens"] == 500 and 400 < tail["approx_tokens"] < 600,
      str(tail["approx_tokens"]))
check("both servers scraped for /metrics", len(set(log["metrics"])) == 2)

# =========================================================== 2. default route
print("\n[2] default routing with --tier-b-base-url and no --route "
      "(task 02 behaviour)")
d2 = os.path.join(OUT, "default")
rc, gen, log, lg = run([
    "--model", "tier-a", "--tier-b-base-url", "http://127.0.0.1:8004/v1",
    "--tier-b-model", "tier-b", "--ambient-period", "4", "--scene-period", "6",
    "--duration", "5", "--warmup", "0", "--out", d2])
c2 = json.load(open(os.path.join(d2, "summary.json")))["config"]
check("ambient/scene/floor default to tier-b",
      [c2["routing"][k] for k in ("ambient", "scene", "floor")]
      == ["tier-b"] * 3, str(c2["routing"]))

# ============================================================ 3. align, exact
print("\n[3] --align-prefix 1600 against a fake /tokenize "
      "(1 token per ~4 chars; overshoot handled)")


def tok_chars(url, body):
    text = (body["messages"][0]["content"] if "messages" in body
            else body["prompt"])
    return Resp(200, payload={"count": len(text) // 4 + 5,
                              "max_model_len": 40960, "tokens": []})


d3 = os.path.join(OUT, "align")
rc, gen, log, lg = run([
    "--model", "tier-a", "--align-prefix", "1600",
    "--ambient-period", "9", "--scene-period", "9", "--floor-period", "9",
    "--duration", "3", "--warmup", "0", "--out", d3], tok_chars)
c3 = json.load(open(os.path.join(d3, "summary.json")))["config"]
check("exit 0", rc == 0)
check("/tokenize URL is the root, not /v1",
      log["tokenize"] and log["tokenize"][0][0]
      == "http://127.0.0.1:8000/tokenize", str(log["tokenize"][:1]))
check("messages form used first",
      log["tokenize"][0][1] == sorted(["model", "messages",
                                       "add_generation_prompt",
                                       "add_special_tokens",
                                       "chat_template_kwargs"]),
      str(log["tokenize"][0][1]))
check("prefix_tokens_after is a multiple of 1600",
      c3["prefix_tokens_after"] % 1600 == 0,
      f"{c3['prefix_tokens_before']} -> {c3['prefix_tokens_after']}")
check("padding only grew the prefix",
      c3["prefix_tokens_after"] > c3["prefix_tokens_before"])
check("at most 11 /tokenize calls (1 probe + <=10 iterations)",
      len(log["tokenize"]) <= 11, f"{len(log['tokenize'])} calls")
check("the padded prefix is what the run sent",
      log["chat"] and lg.INTERACTIVE_PREFIX
      == log["chat"][0][1]["messages"][0]["content"])
check("filler is deterministic",
      lg.align_filler(50) == lg.align_filler(50)
      and lg.align_filler(50).startswith(lg.ALIGN_HEAD))
check("config carries the note and method",
      c3["align_prefix"] == 1600 and c3["align_prefix_method"] == "messages"
      and "filler words" in c3["align_prefix_note"],
      c3["align_prefix_note"])

# ================================================= 4. align, prompt fallback
print("\n[4] --align-prefix with a server that refuses the messages form")


def tok_prompt_only(url, body):
    if "messages" in body:
        return Resp(400, text="messages form not supported")
    return Resp(200, payload={"count": len(body["prompt"]) // 4 + 5,
                              "max_model_len": 40960, "tokens": []})


d4 = os.path.join(OUT, "align-fallback")
rc, gen, log, lg = run([
    "--model", "tier-a", "--align-prefix", "512",
    "--ambient-period", "9", "--scene-period", "9", "--floor-period", "9",
    "--duration", "2", "--warmup", "0", "--out", d4], tok_prompt_only)
c4 = json.load(open(os.path.join(d4, "summary.json")))["config"]
check("exit 0 and the prompt form was used",
      rc == 0 and c4["align_prefix_method"] == "prompt",
      str(c4["align_prefix_method"]))
check("aligned to 512", c4["prefix_tokens_after"] % 512 == 0,
      f"{c4['prefix_tokens_before']} -> {c4['prefix_tokens_after']}")

# ================================================ 5. align, unreachable count
print("\n[5] --align-prefix that cannot converge -> the run refuses to start")


def tok_parity(url, body):
    text = (body["messages"][0]["content"] if "messages" in body
            else body["prompt"])
    # every filler word costs exactly 2 tokens off an odd base: no multiple of
    # 1600 is ever reachable
    return Resp(200, payload={"count": 2 * len(text.split()) + 1,
                              "max_model_len": 40960, "tokens": []})


d5 = os.path.join(OUT, "align-fail")
rc, gen, log, lg = run([
    "--model", "tier-a", "--align-prefix", "1600",
    "--duration", "2", "--warmup", "0", "--out", d5], tok_parity)
check("exit 3, no summary.json, no load sent",
      rc == 3 and not os.path.exists(os.path.join(d5, "summary.json"))
      and not log["chat"], f"rc={rc} chat={len(log['chat'])}")
check("stopped after 11 /tokenize calls", len(log["tokenize"]) == 11,
      str(len(log["tokenize"])))

# ================================================== 6. /tokenize unreachable
print("\n[6] --align-prefix with /tokenize erroring -> the run refuses too")


def tok_boom(url, body):
    raise ConnectionError("connection refused")


d6 = os.path.join(OUT, "align-down")
rc, gen, log, lg = run([
    "--model", "tier-a", "--align-prefix", "1600",
    "--duration", "2", "--warmup", "0", "--out", d6], tok_boom)
check("exit 3 and no load sent", rc == 3 and not log["chat"], f"rc={rc}")

# ============================================================ 7. bad --route
print("\n[7] argument validation")
lg = load_module()
for argv, why in ((["--model", "x", "--route", "interactive=b"],
                   "interactive=b refused"),
                  (["--model", "x", "--route", "floor=c"], "TARGET must be a|b"),
                  (["--model", "x", "--route", "gossip=a"], "unknown stream"),
                  (["--model", "x", "--route", "floor=b"],
                   "b without --tier-b-base-url"),
                  (["--model", "x", "--ambient-period", "0"],
                   "period must be > 0")):
    try:
        lg.parse_args(argv)
        check(why, False, "no error raised")
    except SystemExit as exc:
        check(why, exc.code == 2, f"exit {exc.code}")

print("\n" + ("ALL STUB CHECKS PASSED" if not FAILS
              else f"{len(FAILS)} FAILED: {FAILS}"))
shutil.rmtree(OUT, ignore_errors=True)
sys.exit(1 if FAILS else 0)
