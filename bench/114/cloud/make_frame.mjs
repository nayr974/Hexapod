// Task 114 Part D: a synthetic 640x360 "room" JPEG for the look harness's
// frame route (no image library on the cloud box, and the bundled ffmpeg has no
// test source). Two face-shaped discs sit where look_server.py's faces.json
// puts its boxes at t=0, so the overlay can be checked against the picture.
//   node bench/114/cloud/make_frame.mjs <out.jpg>
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
const out = process.argv[2];
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const p = await b.newPage({ viewport: { width: 640, height: 360 } });
await p.setContent(`<body style="margin:0;width:640px;height:360px;overflow:hidden;
  background:linear-gradient(#4b5563,#1f2937 70%,#3f3f46)">
  <div style="position:absolute;left:40px;top:40px;width:150px;height:100px;background:#94a3b8;border:6px solid #cbd5e1"></div>
  <div style="position:absolute;left:470px;top:190px;width:120px;height:150px;background:#78350f"></div>
  <div style="position:absolute;left:205px;top:95px;width:70px;height:88px;border-radius:50%;background:#e2b48c"></div>
  <div style="position:absolute;left:390px;top:120px;width:55px;height:70px;border-radius:50%;background:#c68e5f"></div>
  <div style="position:absolute;left:10px;bottom:8px;font:14px monospace;color:#e5e7eb">look harness frame</div></body>`);
await p.screenshot({ path: out, type: "jpeg", quality: 80 });
await b.close();
