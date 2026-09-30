// Task 119 Part E: the Voice page's clone form, driven headless against
// bench/121/cloud/look_server.py (new brain on :18798, old brain on :18799).
//   node bench/121/cloud/look_121.mjs <out-dir> <clip.wav>
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "look-121");
const CLIP = path.resolve(process.argv[3]);
fs.mkdirSync(OUT, { recursive: true });
const TOKEN = "c1-local-look-not-a-secret";
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const report = {};
const errs = [];
async function open(base) {
  const ctx = await b.newContext({ viewport: { width: 1300, height: 900 } });
  const p = await ctx.newPage();
  p.on("pageerror", e => errs.push(e.message));
  p.on("console", m => { if (m.type() === "error" && !/frame-ancestors|Failed to load resource/.test(m.text())) errs.push(m.text()); });
  await p.goto(base + "/console/");
  await p.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
  await p.goto(base + "/console/#/voice"); await p.reload(); await p.waitForTimeout(2500);
  return p;
}
const cloneCard = p => p.evaluate(() => {
  const c = Array.from(document.querySelectorAll("section.card")).find(x => x.querySelector("h2").textContent === "A new voice");
  return { text: c.innerText, forms: c.querySelectorAll("form").length, inputs: c.querySelectorAll("input,textarea").length };
});

// 1. An old brain: no form, and the card says why.
const old = await open("http://127.0.0.1:18799");
report.old = await cloneCard(old);
await old.screenshot({ path: path.join(OUT, "voice-old-brain.png"), fullPage: true });

// 2. A brain with the forwarder: the form, then a clone through it.
const p = await open("http://127.0.0.1:18798");
report.before = await cloneCard(p);
const card = p.locator("section.card", { hasText: "A new voice" });
await card.locator("input[type=file]").setInputFiles(CLIP);
await card.locator("textarea").fill("placeholder words of the clip");
await card.locator("input[type=text]").fill("Evening Voice");
await card.locator("button[type=submit]").click();
await p.waitForTimeout(1500);
report.sent = await card.locator(".note").last().textContent();
// 3. The same name again, without replace: the speech box's 409 comes back.
await card.locator("button[type=submit]").click();
await p.waitForTimeout(1500);
report.again = await card.locator(".note").last().textContent();
// 4. With replace ticked.
await card.locator("input[type=checkbox]").check();
await card.locator("button[type=submit]").click();
await p.waitForTimeout(1500);
report.replaced = await card.locator(".note").last().textContent();
await p.screenshot({ path: path.join(OUT, "voice-new-brain.png"), fullPage: true });
report.errors = errs;
fs.writeFileSync(path.join(OUT, "look-121.json"), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
await b.close();
