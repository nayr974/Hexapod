// Task 120: the top bar's worst-of dot and the Speakers page, driven headless
// against bench/120/cloud/look_server.py on 127.0.0.1:18797.
//   node bench/120/cloud/look_120.mjs <out-dir>
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "look-120");
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:18797", TOKEN = "c1-local-look-not-a-secret";
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const report = {};
const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } });
const p = await ctx.newPage();
const errs = [];
p.on("pageerror", e => errs.push(e.message));
p.on("console", m => { if (m.type() === "error" && !/frame-ancestors|Failed to load resource/.test(m.text())) errs.push(m.text()); });
await p.goto(BASE + "/console/");
await p.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
const go = async hash => { await p.goto(BASE + "/console/#/" + hash); await p.reload(); await p.waitForTimeout(3000); };

// 1. The dot, on a page that is NOT Overview (it used to be set by Overview only).
await go("speakers");
report.dot = await p.evaluate(() => ({
  cls: document.querySelector("#d-brain").className,
  label: document.querySelector("#c-brain").textContent.trim(),
}));
await p.click("#c-brain");
await p.waitForTimeout(300);
report.pop = await p.evaluate(() => {
  const pop = document.querySelector("#health-pop");
  return {
    open: !pop.classList.contains("hidden"),
    rows: Array.from(pop.querySelectorAll("tbody tr")).map(tr =>
      Array.from(tr.querySelectorAll("td")).map(td => td.textContent.trim())),
    note: (pop.querySelector("p.note") || {}).textContent,
    link: !!pop.querySelector('a[href="#/health"]'),
  };
});
await p.screenshot({ path: path.join(OUT, "health-pop.png") });
await p.keyboard.press("Escape");
report.popClosedByEscape = await p.evaluate(() => document.querySelector("#health-pop").classList.contains("hidden"));

// 2. The Speakers page: three voice turns offered, the typed one not.
report.speakers = await p.evaluate(() => {
  const cards = Array.from(document.querySelectorAll("section.card"));
  const heard = cards.find(c => c.querySelector("h2").textContent === "Voices heard");
  return {
    rows: Array.from(heard.querySelectorAll("tbody tr")).map(tr =>
      Array.from(tr.querySelectorAll("td")).slice(0, 4).map(td => td.textContent.trim())),
    forms: heard.querySelectorAll("form").length,
    tabs: Array.from(document.querySelectorAll("#nav a")).map(a => a.textContent),
  };
});
// Name turn 2's voice.
const row2 = p.locator("section.card", { hasText: "Voices heard" }).locator("tbody tr", { hasText: "speaker_1" });
await row2.locator("input").fill("Sam");
await row2.locator("button[type=submit]").click();
await p.waitForTimeout(600);
report.afterName = { note: await row2.locator(".note").textContent() };
await p.waitForTimeout(2000);
report.afterReload = await p.evaluate(() => {
  const cards = Array.from(document.querySelectorAll("section.card"));
  const bound = cards.find(c => c.querySelector("h2").textContent === "Names given");
  const heard = cards.find(c => c.querySelector("h2").textContent === "Voices heard");
  return {
    bindings: Array.from(bound.querySelectorAll("tbody tr")).map(tr =>
      Array.from(tr.querySelectorAll("td")).map(td => td.textContent.trim())),
    namedCol: Array.from(heard.querySelectorAll("tbody tr")).map(tr => tr.querySelectorAll("td")[3].textContent.trim()),
  };
});
await p.screenshot({ path: path.join(OUT, "speakers.png"), fullPage: true });

// 3. Robot's "Not built here" card no longer lists the relabel view.
await go("robot");
report.robotCard = await p.evaluate(() =>
  Array.from(document.querySelectorAll("dt")).map(d => d.textContent));

// 4. Phone width: no horizontal scroll with the popover open.
await p.setViewportSize({ width: 390, height: 800 });
await go("speakers");
await p.click("#c-brain");
await p.waitForTimeout(300);
report.phone = await p.evaluate(() => ({
  scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth,
  popRight: document.querySelector("#health-pop").getBoundingClientRect().right,
}));
report.errors = errs;
fs.writeFileSync(path.join(OUT, "look-120.json"), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
await b.close();
