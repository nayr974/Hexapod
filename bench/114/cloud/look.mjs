// Task 114: look at the organism pages, headless, against a SEEDED store and
// an EMPTY one (bench/114/cloud/look_server.py on 127.0.0.1:18793 and :18794).
//
//   node bench/114/cloud/look.mjs <out-dir>
//
// For every page: error boxes on the page, console errors, how many wires were
// drawn, how many summary blocks there are, and a full-page screenshot. On the
// seeded Home it then publishes real stream events through the harness's emit
// hook and samples the travelling dots, because "a pulse moves" is a claim a
// screenshot cannot make. A throwaway token for a throwaway brain; no live
// store is opened by anything here.
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "look-out");
fs.mkdirSync(OUT, { recursive: true });
const TOKEN = "c1-local-look-not-a-secret";
const STORES = { seeded: "http://127.0.0.1:18793", empty: "http://127.0.0.1:18794" };
const PAGES = [
  "home", "world", "perceive", "feel", "think", "act", "remember",
  "world/room", "world/objects", "world/obj/obj:mug", "world/person/anon:1",
  "perceive/camera", "perceive/faults", "perceive/hearing",
  "feel/mood-now", "feel/drives", "feel/opinions",
  "think/decisions", "think/what-it-was-told", "think/rhythm", "think/reverie-arms",
  "think/preoccupation-row", "think/preoccupation",
  "act/conversation", "act/speech-today", "act/runs", "act/first-sound",
  "remember/becoming",
  // Brief 649: the cards drawn from what was already served, and the pages
  // Settings shares with a stage. The three addresses above that folded away
  // (feel/mood-now, think/preoccupation-row, act/first-sound) stay in the
  // list on purpose: each must still land, on the card that took it in.
  "world/people", "perceive/was-that-for-me", "feel/mood", "feel/what-moved-it",
  "think/its-own-thinking", "think/noticed", "think/goals", "think/belief",
  "think/kinds-of-thought", "act/speed", "act/voice-and-sounds", "act/head-and-gaze",
  "act/movement-limits", "act/tools", "remember/last-night", "remember/episodes",
  "remember/links", "remember/store", "think/rhythm-row", "act/body-pose",
  "remember/chapters",
  // Slice 3 (the plan's 7.2): the cards over ledger rows asked for by event.
  // perceive/hearing above gained the day's lines.
  "perceive/body-senses", "act/expression", "remember/recall",
];

const browser = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" })
  .catch(() => chromium.launch());
const report = {};
for (const [store, base] of Object.entries(STORES)) {
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on("console", m => { if (m.type() === "error") consoleErrors.push(m.text()); });
  page.on("pageerror", e => consoleErrors.push("pageerror: " + e.message));
  await page.goto(base + "/console/");
  await page.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
  report[store] = {};
  for (const p of PAGES) {
    consoleErrors.length = 0;
    await page.goto(base + "/console/#/" + p);
    await page.reload();
    await page.waitForTimeout(p === "home" || !p.includes("/") ? 7000 : 4500);
    const r = await page.evaluate(() => ({
      title: (document.querySelector("#view h2") || {}).textContent || null,
      errs: Array.from(document.querySelectorAll("#view .err")).map(e => e.textContent.slice(0, 160)),
      wires: document.querySelectorAll("svg.wires path.wire").length,
      flowWires: document.querySelectorAll("svg.wires path.wire.flow").length,
      nodes: document.querySelectorAll(".org .node").length,
      active: Array.from(document.querySelectorAll(".org .node.on")).map(n => n.querySelector(".nm").textContent),
      blocks: document.querySelectorAll("a.oblk").length,
      blocksLoading: Array.from(document.querySelectorAll("a.oblk .v")).filter(v => v.textContent === "…").length,
      leafnav: Array.from(document.querySelectorAll(".leafnav a")).map(a => a.textContent),
      cards: Array.from(document.querySelectorAll("#view > section.card > h2, #view section.card > h2")).map(h => h.textContent).slice(0, 12),
      horizontalScroll: document.documentElement.scrollWidth > window.innerWidth,
    }));
    r.consoleErrors = consoleErrors.slice();
    report[store][p] = r;
    await page.screenshot({ path: path.join(OUT, `${store}-${p.replace(/[/:]/g, "_")}.png`), fullPage: true });
  }

  if (store === "seeded") {
    // The pulses. Each emit is a real publish on the brain's own bus, and the
    // page receives it through the real SSE path.
    await page.goto(base + "/console/#/home");
    await page.reload();
    await page.waitForTimeout(6000);
    const emit = (name, body) => page.evaluate(([b, n, d]) =>
      fetch(b + "/look/emit/" + n, { method: "POST", headers: { "Content-Type": "application/json" },
                                      body: JSON.stringify(d) }).then(r => r.status), [base, name, body]);
    const sample = async ms => {
      const seen = { max: 0, classes: {}, wires: new Set() };
      const t0 = Date.now();
      while (Date.now() - t0 < ms) {
        const s = await page.evaluate(() => Array.from(document.querySelectorAll("svg.wires circle.pd:not(.halo)"))
          .map(c => ({ cls: c.getAttribute("class"), x: +c.getAttribute("cx"), y: +c.getAttribute("cy") })));
        seen.max = Math.max(seen.max, s.length);
        for (const d of s) seen.classes[d.cls] = (seen.classes[d.cls] || 0) + 1;
        await page.waitForTimeout(40);
      }
      return seen;
    };
    const pulses = {};
    for (const [label, name, body] of [
      ["heard (voice user_message)", "frame", { type: "user_message", trigger: "voice", run_id: "look-1" }],
      ["a run answers (first delta)", "assistant_delta", { type: "assistant_delta", run_id: "look-1", seq: 0 }],
      ["speech out (second delta)", "assistant_delta", { type: "assistant_delta", run_id: "look-1", seq: 1 }],
      ["kept (turn)", "turn", { id: 9999, role: "assistant" }],
      ["tool call", "frame", { type: "tool_call", run_id: "look-1", name: "look" }],
      ["job (no flow)", "job", { key: "x" }],
    ]) {
      const status = await emit(name, body);
      const s = await sample(1600);
      pulses[label] = { status, maxDots: s.max, classes: s.classes };
      await page.waitForTimeout(1300);
    }
    // a dot caught mid-flight, for the record
    await emit("frame", { type: "user_message", trigger: "voice", run_id: "look-2" });
    await page.waitForTimeout(260);
    await page.screenshot({ path: path.join(OUT, "seeded-home-pulse-midflight.png") });
    report.pulses = pulses;
  }

  // The dark theme, which is what the console's own tokens default to.
  const dark = await browser.newContext({ viewport: { width: 1400, height: 900 }, colorScheme: "dark" });
  const dp = await dark.newPage();
  await dp.goto(base + "/console/");
  await dp.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
  for (const p of ["home", "act"]) {
    await dp.goto(base + "/console/#/" + p);
    await dp.reload();
    await dp.waitForTimeout(6000);
    await dp.screenshot({ path: path.join(OUT, `${store}-dark-${p}.png`), fullPage: true });
  }
  await dark.close();

  // Home at phone width: the lanes must wrap as units and nothing may scroll sideways.
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const pp = await phone.newPage();
  await pp.goto(base + "/console/");
  await pp.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
  for (const p of ["home", "think", "think/decisions"]) {
    await pp.goto(base + "/console/#/" + p);
    await pp.reload();
    await pp.waitForTimeout(4500);
    report[store]["phone:" + p] = await pp.evaluate(() => ({
      horizontalScroll: document.documentElement.scrollWidth > window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
    }));
    await pp.screenshot({ path: path.join(OUT, `${store}-phone-${p.replace(/\//g, "_")}.png`), fullPage: true });
  }
  await phone.close();
  await ctx.close();
}
await browser.close();
fs.writeFileSync(path.join(OUT, "look.json"), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
