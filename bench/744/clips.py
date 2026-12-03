"""Brief 744: one clip per arm for his ear: the four sentences (the three listening
sentences and "I will back you up.") as the bench copy rendered them
(out/pcm/<tag>/s0..s3.pcm), each followed by 400 ms of silence, 24 kHz mono int16.
A sentence longer than 8 s (the runaway renders at 1 or 3 codebooks) is cut at 8 s.
usage: python3 -I clips.py <scratch>/out <dest dir> <tag> ..."""
import sys, wave
src, dest, tags = sys.argv[1], sys.argv[2], sys.argv[3:]
CAP = 2 * 24000 * 8
for tag in tags:
    frames = b""
    for i in range(4):
        frames += open(f"{src}/pcm/{tag}/s{i}.pcm", "rb").read()[:CAP] + b"\0" * (2 * 24000 * 400 // 1000)
    with wave.open(f"{dest}/{tag}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(frames)
    print(tag, len(frames))
