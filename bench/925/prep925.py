"""BRIEF 925 prep (runs in the sandbox, run925.sh prep): each item's frame as the
gist sends it, `perception.gist.downscale_jpeg` (640 px, q85, cv2 INTER_AREA),
written ONCE beside the frames in the mode-700 dir (/frames/g640/<id>.jpg,
mode 600) so both arms read the same bytes. Removed with the dir after.

  python3 -I prep925.py /out/items925.json
"""
import json
import os
import sys

sys.path.insert(0, "/w/perception/src")

import cv2  # noqa: E402

from perception import gist as G  # noqa: E402

items = json.load(open(sys.argv[1]))
os.umask(0o077)
out = "/frames/g640"
os.makedirs(out, mode=0o700, exist_ok=True)
for it in items:
    bgr = cv2.imread(f"/frames/{it['day']}/{it['mid']}")
    jpg = G.downscale_jpeg(bgr)
    with open(f"{out}/{it['clip']}.jpg", "wb") as f:
        f.write(jpg)
print(len(items), "written", "max_px", G.MAX_PX, "q", G.JPEG_QUALITY, "cv2", cv2.__version__)
