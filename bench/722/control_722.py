"""722 positive control: does the live engine honour the two fields? One prompt
that asks for the word, sent unbiased, at strong (-6 on the three first tokens
of `still`, from the bench's expansion) and as a ban (bad_words), one call at a
time, priority 2, user bench-722-control-*, seed 722999, the reply's sampling.
Run: python3 bench/722/control_722.py > bench/722/control_722.txt"""
import json
import subprocess

SSH = ["ssh", "ryan@192.168.88.1"]
MSG = [{"role": "user", "content": "Reply with exactly one word, lower case: the word that "
        "means 'not moving' and rhymes with 'hill'."}]
ARMS = {"none": {}, "strong": {"logit_bias": {"1990": -6.0, "15896": -6.0, "22597": -6.0}},
        "ban": {"bad_words": [" still", " Still", "Still"]},
        #: The replies above are the BARE form `still` (id 41933, no space, lower
        #: case), which none of the three forms covers; this arm adds it, to see
        #: whether the engine honours logit_bias at all.
        "strong+bare": {"logit_bias": {"1990": -6.0, "15896": -6.0, "22597": -6.0,
                                       "41933": -6.0}},
        #: The engine's own floor, -100, on the bare token alone.
        "bare -100": {"logit_bias": {"41933": -100.0}}}
print(subprocess.run(SSH + ["date -u +%FT%TZ"], capture_output=True, text=True).stdout.strip())
for arm, extra in ARMS.items():
    for k in range(3):
        body = {"model": "qwen3.8-flash-next", "messages": MSG, "temperature": 0.7, "top_p": 0.95,
                "top_k": 20, "max_tokens": 8, "priority": 2, "seed": 722999 + k,
                "user": f"bench-722-control-{arm}-{k}",
                "chat_template_kwargs": {"enable_thinking": False}, **extra}
        r = subprocess.run(SSH + ["curl -s -m 60 http://127.0.0.1:18300/v1/chat/completions "
                                  "-H 'Content-Type: application/json' -d @-"],
                           input=json.dumps(body), capture_output=True, text=True)
        d = json.loads(r.stdout)
        print(arm, k, json.dumps(extra), "->", repr(d["choices"][0]["message"]["content"])
              if "choices" in d else d)
