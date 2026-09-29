// Task 117: the consolidations, driven headless against
// bench/116/cloud/look_server.py on 127.0.0.1:18796.
//   node bench/117/cloud/look_117.mjs <out-dir>
// What is read back: an old Live address lands on the organism page; the World
// person page now carries the pictures and the wakes; Room links there; Robot
// has one units table with buttons and no second volume control; the Live
// tabs are the debugging wall's four; Pause stops every poll.
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "look-117");
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:18796", TOKEN = "c1-local-look-not-a-secret";
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const report = {};
const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } });
const p = await ctx.newPage();
const errs = [], requests = [];
p.on("pageerror", e => errs.push(e.message));
p.on("console", m => { if (m.type() === "error" && !/frame-ancestors|Failed to load resource/.test(m.text())) errs.push(m.text()); });
p.on("request", r => { if (r.url().includes("/api/")) requests.push({ t: Date.now(), u: r.url().replace(BASE, "") }); });
await p.goto(BASE + "/console/");
await p.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
const go = async hash => { await p.goto(BASE + "/console/#/" + hash); await p.reload(); await p.waitForTimeout(2500); };
const navs = () => p.evaluate(() => ({
  mode: (document.querySelector("#modes button.on") || {}).textContent,
  tabs: Array.from(document.querySelectorAll("#nav a")).map(a => a.textContent),
  on: (document.querySelector("#nav a.on") || {}).textContent,
}));

// 1. The old Live address of Room lands on World's Room page, under the map.
await go("room");
report.room = Object.assign(await navs(), await p.evaluate(() => ({
  hash: location.hash,
  map: !!document.querySelector(".organism, svg.wires, .omap"),
  strip: document.querySelectorAll(".camstrip").length,
  personLinks: Array.from(document.querySelectorAll('a[href^="#/world/person/"]')).length,
  inlinePerson: Array.from(document.querySelectorAll("h2")).some(h => h.textContent === "Person"),
})));
await p.screenshot({ path: path.join(OUT, "117-room-under-world.png"), fullPage: true });

// 2. The World person page of an unnamed stranger: pictures and wakes.
await go("world/person/" + encodeURIComponent("anon:a1b2c3"));
await p.waitForTimeout(1000);
report.person = await p.evaluate(() => ({
  cards: Array.from(document.querySelectorAll("section.card > h2")).map(h => h.textContent),
  pictures: Array.from(document.querySelectorAll("figure.mint img")).filter(i => i.naturalWidth > 0).length,
}));
await p.screenshot({ path: path.join(OUT, "117-person.png"), fullPage: true });
await go("world/person/" + encodeURIComponent("id:Ryan"));
await p.waitForTimeout(800);
report.personNamed = await p.evaluate(() => ({ pictures: document.querySelectorAll("figure.mint").length }));

// 3. Robot: one units table with buttons; no second volume control.
await go("robot");
report.robot = await p.evaluate(() => ({
  cards: Array.from(document.querySelectorAll("section.card > h2")).map(h => h.textContent),
  buttons: document.querySelectorAll("section.card:first-of-type tbody button").length,
  volumeInputs: document.querySelectorAll('input[type="number"], input[type="range"]').length,
}));

// 4. Live mode: the wall's four tabs; the Transcript draws history as bubbles.
await go("live");
report.live = Object.assign(await navs(), await p.evaluate(() => ({
  bubbles: document.querySelectorAll(".scroll.tx .msg").length,
})));
await go("home");
report.home = await navs();

// 5. Pause stops every poll, here Overview's.
await go("overview");
await p.click("#pause");
const t0 = Date.now();
await p.waitForTimeout(12000);
report.paused = requests.filter(r => r.t > t0 + 200 && r.u.startsWith("/api/health")).length;
await p.click("#pause");
const t1 = Date.now();
await p.waitForTimeout(7000);
report.resumed = requests.filter(r => r.t > t1 && r.u.startsWith("/api/health")).length;

report.errors = errs;
await b.close();
fs.writeFileSync(path.join(OUT, "look-117.json"), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
