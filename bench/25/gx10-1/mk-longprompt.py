#!/usr/bin/env python3
"""Part E.4: build a ~100k-token prompt with a checkable answer buried in it,
then measure TTFT (streamed) and decode rate. The answer must be verifiable so
a fast wrong answer is not mistaken for a pass."""
import json,sys,time,urllib.request
S="http://192.168.200.2:8000"
FILLER=("The hexapod's tripod gait keeps three legs in stance at all times, so the "
        "centre of mass stays inside the support polygon throughout the step cycle. ")
MARK="The calibration constant for joint seven is 48273."
def build(target_tokens):
    # tokeniser-agnostic: overshoot on characters, then trim by measured tokens
    body=[]
    n=int(target_tokens*4.66/len(FILLER))+1
    body=[FILLER]*n
    body.insert(len(body)//2, MARK)
    return "".join(body)
def count_tokens(text):
    req=urllib.request.Request(S+"/tokenize",data=json.dumps({"model":"deepseek-v4-flash-dspark","prompt":text}).encode(),
        headers={"Content-Type":"application/json"})
    try: return json.load(urllib.request.urlopen(req,timeout=120)).get("count")
    except Exception as e: return None
if __name__=="__main__":
    text=build(100000)
    c=count_tokens(text)
    print(f"  built prompt: {len(text)} chars, tokenizer says {c} tokens")
    q=text+"\n\nQuestion: what is the calibration constant for joint seven? Answer with just the number."
    c2=count_tokens(q)
    print(f"  with question: {c2} tokens")
    open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/longprompt.txt','w').write(q)
    print("  saved to scratchpad/longprompt.txt")
