// Task 114 Part D: does the page's CSP let a blob: thumbnail show? Loads the
// Room view (which has shown the frame as a blob: URL since task 33) and the
// Perceive > Camera page, and reports CSP refusals from the console and whether
// the Room view's <img> decoded. Run once per variant of the bundle.
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
const base = process.argv[2] || "http://127.0.0.1:18795";
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const p = await b.newPage();
const refused = [];
p.on("console", m => { if (/Content Security Policy/.test(m.text()) && /blob:/.test(m.text())) refused.push(m.text().slice(0, 140)); });
await p.goto(base + "/console/");
await p.evaluate(() => sessionStorage.setItem("hexapod.console.token", "c1-local-look-not-a-secret"));
await p.goto(base + "/console/#/room"); await p.reload(); await p.waitForTimeout(4000);
const roomImg = await p.evaluate(() => { const i = document.querySelector(".shot img"); return i ? { natural: i.naturalWidth, complete: i.complete } : null; });
await p.goto(base + "/console/#/perceive/camera"); await p.waitForTimeout(4000);
console.log(JSON.stringify({ roomImg, refused: refused.length, sample: refused[0] || null }));
await b.close();
