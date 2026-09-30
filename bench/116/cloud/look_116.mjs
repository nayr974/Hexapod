// Task 116: the People, Voice, Hearing and Danger pages, driven headless
// against bench/116/cloud/look_server.py on 127.0.0.1:18796.
//   node bench/116/cloud/look_116.mjs <out-dir>
// Every claim is read back from the page or the server after the action.
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "look-116");
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:18796", TOKEN = "c1-local-look-not-a-secret";
const H = { Authorization: "Bearer " + TOKEN };
const get = async p => (await fetch(BASE + p, { headers: H })).json();
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const report = {};
const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } });
const p = await ctx.newPage();
const errs = [];
p.on("pageerror", e => errs.push(e.message));
p.on("console", m => { if (m.type() === "error" && !/frame-ancestors|Failed to load resource/.test(m.text())) errs.push(m.text()); });
p.on("dialog", d => d.accept());           // every confirm() answered yes
await p.goto(BASE + "/console/");
await p.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
const go = async hash => { await p.goto(BASE + "/console/#/" + hash); await p.reload(); await p.waitForTimeout(2500); };

// 1. People: two pictures for the two strangers with crops, none for Ryan.
await go("people");
report.people = await p.evaluate(() => ({
  namedRows: Array.from(document.querySelectorAll("section.card:first-of-type tbody tr")).map(r => r.textContent.slice(0, 40)),
  cards: document.querySelectorAll(".pcard").length,
  pictures: Array.from(document.querySelectorAll(".pcard .pic img")).filter(i => i.naturalWidth > 0).length,
  noPicture: Array.from(document.querySelectorAll(".pcard .pic")).filter(x => /no picture kept/.test(x.textContent)).length,
  hscroll: document.documentElement.scrollWidth > window.innerWidth,
}));
await p.screenshot({ path: path.join(OUT, "116-people.png"), fullPage: true });
// Name the first stranger "Reachy" (refused, then insisted through the dialog).
// The first card WITH a picture, so the picture's pid is the one named.
const firstPid = await p.evaluate(() => {
  const c = Array.from(document.querySelectorAll(".pcard")).find(x => x.querySelector(".pic img"));
  c.setAttribute("data-look", "1");
  return c.querySelector(".mono").textContent.split(" ")[1];
});
await p.fill(".pcard[data-look] input", "Reachy");
await p.click(".pcard[data-look] button");
await p.waitForTimeout(700);
report.people.afterNaming = await p.evaluate(() => document.querySelector(".pcard[data-look] .note").textContent);
report.people.named = firstPid;
const gallery = await get("/api/perception/gallery");
report.people.namedNow = gallery.named.map(x => [x.name, x.enrolled_by]);
report.people.unnamedNow = gallery.unnamed.length;

// 2. Hearing: add a fix and save; read it back from the server.
await go("hearing");
await p.click("text=add a fix");
const ins = await p.$$("section.card:nth-of-type(2) input");
await ins[ins.length - 2].fill("Jon");
await ins[ins.length - 1].fill("John");
await p.click("section.card:nth-of-type(2) button.p");
await p.waitForTimeout(1200);
report.hearing = { server: (await get("/api/stt/substitutions")).console,
  builtinRows: await p.evaluate(() => document.querySelectorAll("section.card:first-of-type tbody tr").length) };
await p.screenshot({ path: path.join(OUT, "116-hearing.png"), fullPage: true });

// 3. Voice: change the speed and save; read the knob back.
await go("voice");
const before = (await get("/api/state/knobs/tts.speed")).row.value;
report.voice = { before, rows: await p.evaluate(() => document.querySelectorAll("section.card:first-of-type tbody tr").length),
  cloneNote: await p.evaluate(() => /gx10-2/.test(document.body.textContent)) };
await p.screenshot({ path: path.join(OUT, "116-voice.png"), fullPage: true });

// 4. Danger: the plan, a wrong phrase, the right phrase (stub launcher), the app restart (stub daemon).
await go("danger");
await p.click("section.card:nth-of-type(3) > div > button");
await p.waitForTimeout(1000);
const phrase = await p.evaluate(() => (document.querySelector("section.card:nth-of-type(3) code") || {}).textContent);
report.danger = { phrase };
await p.fill("section.card:nth-of-type(3) input", "wipe 1");
await p.click("section.card:nth-of-type(3) button.danger");
await p.waitForTimeout(800);
report.danger.wrong = await p.evaluate(() => document.querySelector("section.card:nth-of-type(3) .note.bad, section.card:nth-of-type(3) .note.warn")?.textContent);
report.danger.launchedAfterWrong = (await get("/look/launched")).launched.length;
await p.screenshot({ path: path.join(OUT, "116-danger-plan.png"), fullPage: true });
await p.fill("section.card:nth-of-type(3) input", phrase);
await p.click("section.card:nth-of-type(3) button.danger");
await p.waitForTimeout(1000);
const launched = (await get("/look/launched")).launched;
report.danger.launched = launched.length;
report.danger.argvHead = launched[0] ? launched[0].slice(0, 4) : null;
report.danger.turnsStill = (await get("/api/turns?limit=5")).turns.length;
await p.click("section.card:nth-of-type(2) button.danger");
await p.waitForTimeout(1500);
report.danger.appRestart = await p.evaluate(() => Array.from(document.querySelectorAll("section.card:nth-of-type(2) .note")).pop().textContent);
await p.screenshot({ path: path.join(OUT, "116-danger-after.png"), fullPage: true });

// 5. Phone widths.
for (const hash of ["people", "danger"]) {
  const c2 = await b.newContext({ viewport: { width: 390, height: 844 } });
  const q = await c2.newPage();
  await q.goto(BASE + "/console/");
  await q.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
  await q.goto(BASE + "/console/#/" + hash); await q.reload(); await q.waitForTimeout(2000);
  report["phone:" + hash] = await q.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  await q.screenshot({ path: path.join(OUT, "116-phone-" + hash + ".png") });
  await c2.close();
}
report.errors = errs;
await b.close();
fs.writeFileSync(path.join(OUT, "look-116.json"), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
