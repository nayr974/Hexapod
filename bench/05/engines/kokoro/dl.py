from huggingface_hub import hf_hub_download
import hashlib, os, json, time
REPO="onnx-community/Kokoro-82M-v1.0-ONNX"; REV="1939ad2a8e416c0acfeecc08a694d14ef25f2231"
VOICES="""af af_alloy af_aoede af_bella af_heart af_jessica af_kore af_nicole af_nova af_river af_sarah af_sky
am_adam am_echo am_eric am_fenrir am_liam am_michael am_onyx am_puck am_santa
bf_alice bf_emma bf_isabella bf_lily bm_daniel bm_fable bm_george bm_lewis
ef_dora em_alex em_santa ff_siwis hf_alpha hf_beta hm_omega hm_psi if_sara im_nicola
jf_alpha jf_gongitsune jf_nezumi jf_tebukuro jm_kumo pf_dora pm_alex pm_santa
zf_xiaobei zf_xiaoni zf_xiaoxiao zf_xiaoyi zm_yunjian zm_yunxi zm_yunxia zm_yunyang""".split()
files=["onnx/model.onnx","config.json","tokenizer.json"]+[f"voices/{v}.bin" for v in VOICES]
paths={}
for f in files:
    for attempt in range(6):
        try:
            paths[f]=hf_hub_download(REPO,f,revision=REV); break
        except Exception as e:
            print(f"retry {attempt} {f}: {type(e).__name__}", flush=True)
            time.sleep(3*(attempt+1))
    else:
        raise SystemExit(f"FAILED {f}")
print("downloaded",len(paths),"files")
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as fh:
        for b in iter(lambda: fh.read(1<<20), b''): h.update(b)
    return h.hexdigest()
for f in ["onnx/model.onnx","config.json","tokenizer.json","voices/af_heart.bin"]:
    print(f"sha256 {sha(paths[f])}  {os.path.getsize(paths[f])}  {f}")
json.dump(paths, open("bench/05/engines/kokoro/model/paths.json","w"), indent=1)
print("model at:", paths["onnx/model.onnx"])
