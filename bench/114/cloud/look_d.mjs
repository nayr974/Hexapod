// Task 114 Part D: the camera strip, the radar, the chat panel and the top
// bar's two controls, driven headless against look_server.py with
// LOOK_CAMERA=1 on 127.0.0.1:18795.
//   node bench/114/cloud/look_d.mjs <out-dir>
// Every claim is read back from the page or from the server after the action,
// never from the action having been sent.
import { chromium } from "/opt/node22/lib/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "look-d");
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:18795", TOKEN = "c1-local-look-not-a-secret";
const H = { Authorization: "Bearer " + TOKEN };
const get = async p => (await fetch(BASE + p, { headers: H })).json();
const b = await chromium.launch({ executablePath: "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" });
const report = {};

async function open(ctxOpts, hash) {
  const ctx = await b.newContext(ctxOpts);
  const p = await ctx.newPage();
  const errs = [];
  p.on("pageerror", e => errs.push(e.message));
  p.on("console", m => { if (m.type() === "error" && !/frame-ancestors|Failed to load resource/.test(m.text())) errs.push(m.text()); });
  await p.goto(BASE + "/console/");
  await p.evaluate(t => sessionStorage.setItem("hexapod.console.token", t), TOKEN);
  await p.goto(BASE + "/console/#/" + hash); await p.reload();
  return { ctx, p, errs };
}

// 1. Home: the strip and the compact radar in the Perceive column.
{
  const { ctx, p, errs } = await open({ viewport: { width: 1400, height: 900 } }, "home");
  await p.waitForTimeout(7000);
  report.home = await p.evaluate(() => {
    const strip = document.querySelector(".camstrip");
    return {
      strips: document.querySelectorAll(".camstrip").length,
      frameShown: !!(strip && strip.querySelector("image") && strip.querySelector("image").getAttribute("href")),
      faceBoxes: strip ? strip.querySelectorAll("rect.face").length : 0,
      labels: strip ? Array.from(strip.querySelectorAll("text.flabel")).map(t => t.textContent) : [],
      caption: (document.querySelector(".camstrip + .cap") || {}).textContent || null,
      radarFoot: (document.querySelector(".radar + .cap") || {}).textContent || null,
      radarPeople: document.querySelectorAll(".radar path.person").length,
      radarObjects: document.querySelectorAll(".radar circle.object").length,
      cone: document.querySelectorAll(".radar path.cone").length,
      dock: !!document.querySelector("#chatdock"),
      dockOpenOnArrival: !!document.querySelector("#chatdock.open"),
      hscroll: document.documentElement.scrollWidth > window.innerWidth,
    };
  });
  report.home.errors = errs;
  await p.screenshot({ path: path.join(OUT, "d-home.png"), fullPage: true });
  await ctx.close();
}

// 2. Perceive > Camera: both large.
{
  const { ctx, p, errs } = await open({ viewport: { width: 1400, height: 900 } }, "perceive/camera");
  await p.waitForTimeout(5000);
  const first = await p.evaluate(() => Array.from(document.querySelectorAll(".camstrip.big rect.face")).map(r => +r.getAttribute("x")));
  await p.waitForTimeout(1500);
  const second = await p.evaluate(() => Array.from(document.querySelectorAll(".camstrip.big rect.face")).map(r => +r.getAttribute("x")));
  report.camera = { boxesThen: first, boxesNow: second, moved: JSON.stringify(first) !== JSON.stringify(second),
    radarNames: await p.evaluate(() => Array.from(document.querySelectorAll(".radar text.rname")).map(t => t.textContent)),
    errors: errs };
  await p.screenshot({ path: path.join(OUT, "d-perceive-camera.png"), fullPage: true });
  await ctx.close();
}

// 3. The chat panel: send, and read back what the page and the store say.
{
  const { ctx, p, errs } = await open({ viewport: { width: 1400, height: 900 } }, "feel");
  await p.waitForTimeout(3000);
  await p.click("#chathead button:first-of-type");      // pin
  // Unique per run: the store keeps earlier runs' turns and history draws them.
  const text = "what can you see right now? " + Date.now().toString(36);
  await p.fill("#chatinput", text);
  await p.press("#chatinput", "Enter");
  await p.waitForTimeout(700);
  const midway = await p.evaluate(() => ({
    streaming: document.querySelectorAll("#chatlog .msg.streaming").length,
  }));
  await p.waitForTimeout(3500);
  report.chat = await p.evaluate(t => {
    const bodies = Array.from(document.querySelectorAll("#chatlog .msg .body")).map(b => b.textContent);
    return {
      mine: bodies.filter(x => x === t).length,
      replies: bodies.filter(x => x.startsWith("I can see a mug")).length,
      pendingLeft: document.querySelectorAll("#chatlog .msg.pending").length,
      streamingLeft: document.querySelectorAll("#chatlog .msg.streaming").length,
      pinned: document.body.classList.contains("chatpinned"),
      lastMeta: Array.from(document.querySelectorAll("#chatlog .msg .meta")).slice(-2).map(m => m.textContent),
    };
  }, text);
  report.chat.midway = midway;
  const turns = await get("/api/turns?limit=5");
  report.chat.store = (turns.turns || []).slice(0, 2).map(r => ({ role: r.role, source: r.source, same: r.text === text || r.text.startsWith("I can see") }));
  report.chat.chars = text.length;
  const led = await get("/api/ledger?source=console&limit=5");
  report.chat.ledgerMessageRow = (led.ledger || []).map(r => r.json).filter(j => j.event === "message")
    .map(j => ({ chars: j.chars, carriesText: JSON.stringify(j).includes("what can you see") }))[0] || null;
  report.chat.errors = errs;
  await p.screenshot({ path: path.join(OUT, "d-chat-pinned.png") });

  // 4. The top bar: mute, unmute, volume -- each read back from the server.
  const before = (await get("/api/overview")).act.muted;
  await p.click("#c-mute");
  await p.waitForTimeout(800);
  const afterClick = (await get("/api/state/state/mute")).row.json;
  const chipAfter = await p.textContent("#c-mute");
  await p.click("#c-mute");
  await p.waitForTimeout(800);
  const afterSecond = (await get("/api/state/state/mute")).row.json;
  await p.evaluate(() => { const v = document.querySelector("#vol"); v.value = "55";
    v.dispatchEvent(new Event("input")); v.dispatchEvent(new Event("change")); });
  await p.waitForTimeout(800);
  const knob = await get("/api/state/knobs/robot.volume");
  const vol = await get("/api/state/state/volume");
  report.topbar = { mutedBefore: before, afterFirstClick: afterClick, chipAfter, afterSecondClick: afterSecond,
                    volumeKnob: knob.row.value, volumeState: vol.row.json, volLabel: await p.textContent("#vol-v") };
  await ctx.close();
}

// 5. Phone and dark.
{
  const { ctx, p } = await open({ viewport: { width: 390, height: 844 } }, "home");
  await p.waitForTimeout(5000);
  report.phone = await p.evaluate(() => ({ hscroll: document.documentElement.scrollWidth > window.innerWidth }));
  await p.screenshot({ path: path.join(OUT, "d-phone-home.png") });
  await ctx.close();
}
{
  const { ctx, p } = await open({ viewport: { width: 1400, height: 900 }, colorScheme: "dark" }, "perceive/camera");
  await p.waitForTimeout(5000);
  await p.screenshot({ path: path.join(OUT, "d-dark-camera.png"), fullPage: true });
  await ctx.close();
}
await b.close();
fs.writeFileSync(path.join(OUT, "look-d.json"), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
