// Render the real DentaVerse interface in each context scenario and save self-contained HTML
// snapshots for Figma import (html_to_figma). The running coordinator supplies the true state;
// the WebSocket is intercepted only to place each screen in a documented demo scenario.
//
// Usage (server running on 127.0.0.1:8000):  node tools/export_figma_screens.mjs
// Output: .review/figma/<scenario>.html  (ignored by Git)
import { chromium } from "../frontend/node_modules/@playwright/test/index.mjs";
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const OUT = fileURLToPath(new URL("../.review/figma/", import.meta.url));
mkdirSync(OUT, { recursive: true });
const BASE = "http://127.0.0.1:8000";
const now = () => Date.now() / 1000;

const learner = {
  id: "DV-7F3A21",
  name: "Mahmoud",
  level: "beginner",
  device_name: "Mahmoud's iPhone (demo)",
};
const morning = {
  period: "morning",
  greeting: "Good morning",
  suggestion: "A fresh start: try the guided molar exercise.",
  theme: "light",
};
const night = {
  period: "night",
  greeting: "Working late",
  suggestion: "Night mode is on. Keep it short: a quick quiz, then rest.",
  theme: "dark",
};
const devices = [
  { id: "A4:83:E7:12:7F:3A", name: "Mahmoud's iPhone (demo)", kind: "classic", paired: true, gatt: false, rssi: -52, category: "phone", user: { id: learner.id, name: "Mahmoud", level: "beginner" } },
  { id: "5C:F9:38:44:10:B2", name: "Sara's iPhone (demo)", kind: "classic", paired: false, gatt: false, rssi: -64, category: "phone", user: null },
  { id: "F0:99:B6:65:43:21", name: "Lab tablet (demo)", kind: "classic", paired: false, gatt: false, rssi: -78, category: "computer", user: null },
];
const users = [
  { id: learner.id, name: "Mahmoud", level: "beginner", device_name: learner.device_name, device_hint: "7F:3A", near: true },
  { id: "DV-2C91E0", name: "Dr. Nour", level: "demonstrator", device_name: "Nour's iPhone (demo)", device_hint: "10:B2", near: false },
];
const board = [
  { user_id: "DV-2C91E0", name: "Dr. Nour", score: 8, total: 8, seconds: 74, taken_at: "" },
  { user_id: learner.id, name: "Mahmoud", score: 7, total: 8, seconds: 96, taken_at: "" },
  { user_id: "DV-55A0C4", name: "Sara", score: 6, total: 8, seconds: 120, taken_at: "" },
];

function signedIn(state, time = morning) {
  state.profile = { id: learner.id, name: learner.name, level: learner.level, device_name: learner.device_name };
  state.identity_source = "bluetooth";
  state.content.time = time;
  state.content.greeting = `${time.greeting}, Mahmoud`;
  state.users = users;
  state.leaderboard = board;
  state.welcome = null;
  state.context = { presence: "present", people: 1, audience: false, distance_cm: 60, zone: "medium", fatigue: false, active_seconds: 0, sensing: true };
  state.content.adapt = { scale: 1, presentation: false, compact: false, hide_private: false, banners: [] };
  return state;
}
function workbench(state) {
  Object.assign(state.session, { screen: "workbench", selected_tooth: 16, isolated: true, paused: false, pause_reason: null, checkpoints: ["located", "inspected"] });
  state.content.task = "Inspect the specimen, explore its layers, then position the mirror.";
  return state;
}

const SCENARIOS = {
  "01-studio-morning": (s) => { signedIn(s); s.session.screen = "studio"; return s; },
  "02-welcome-bluetooth": (s) => { signedIn(s); s.session.screen = "studio"; s.welcome = { id: crypto.randomUUID(), kind: "hello", at: now(), name: "Mahmoud", level: "beginner", user_id: learner.id, device_name: learner.device_name, source: "bluetooth" }; return s; },
  "03-identity-bluetooth": (s) => { signedIn(s); s.session.screen = "setup"; s.workers.bluetooth = true; s.services.bluetooth = { status: "running", managed: true, error: null }; s.bluetooth = { status: "idle", error: null, devices, presence: { enabled: true, watched: [devices[0].id], present: [devices[0].id] } }; return s; },
  "04-atlas": (s) => { signedIn(s); s.session.screen = "atlas"; return s; },
  "05-workbench": (s) => workbench(signedIn(s)),
  "06-workbench-presentation": (s) => {
    workbench(signedIn(s));
    s.context = { ...s.context, people: 3, audience: true, distance_cm: 145, zone: "far" };
    s.content.adapt = { scale: 1.35, presentation: true, compact: true, hide_private: true, banners: [{ kind: "audience", text: "3 people watching · presentation mode: larger labels, private notes hidden" }] };
    return s;
  },
  "07-workbench-fatigue": (s) => {
    workbench(signedIn(s));
    s.context = { ...s.context, fatigue: true, active_seconds: 64 };
    s.content.adapt.banners = [{ kind: "fatigue", text: "You have kept your arms raised for a while. Rest them for a moment to avoid fatigue." }];
    return s;
  },
  "08-locked-phone-away": (s) => {
    workbench(signedIn(s));
    s.session.paused = true; s.session.pause_reason = "away";
    s.locked = { user: "Mahmoud", device_name: learner.device_name };
    s.content.recovery = "Mahmoud's phone moved away, so this workspace is locked. Bring the phone back to unlock it.";
    s.content.adapt.banners = [{ kind: "locked", text: "Locked: Mahmoud's phone moved away. Bring it back to continue." }];
    return s;
  },
  "09-quiz": (s) => { signedIn(s); s.session.screen = "quiz"; s.content.quiz = { hints: true, seconds: null }; return s; },
  "10-studio-night": (s) => { signedIn(s, night); s.session.screen = "studio"; return s; },
  "11-guide-air-drawing": (s) => { signedIn(s); s.session.screen = "guide"; return s; },
  "12-preferences-teach": (s) => { signedIn(s); s.session.screen = "preferences"; s.vision.draw_counts = { circle: 3, V: 2, Z: 1 }; return s; },
};

async function snapshot(page) {
  // Replace the WebGL canvas with a captured image so the 3D tooth survives as a static layer.
  const canvases = page.locator("canvas");
  const images = [];
  for (let i = 0; i < (await canvases.count()); i++) {
    const box = await canvases.nth(i).boundingBox();
    images.push(box && box.width > 4 ? (await canvases.nth(i).screenshot()).toString("base64") : null);
  }
  return page.evaluate((images) => {
    const css = [...document.styleSheets]
      .flatMap((sheet) => { try { return [...sheet.cssRules].map((rule) => rule.cssText); } catch { return []; } })
      .filter((text) => !text.startsWith("@import"))
      .join("\n");
    // Mark invisible elements on the live page so the static copy omits them (Figma would show them).
    const liveAll = [...document.body.querySelectorAll("*")];
    liveAll.forEach((el) => {
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) === 0) el.setAttribute("data-dv-hidden", "");
    });
    const clone = document.documentElement.cloneNode(true);
    liveAll.forEach((el) => el.removeAttribute("data-dv-hidden"));
    clone.querySelectorAll("[data-dv-hidden]").forEach((el) => el.remove());
    clone.querySelectorAll("script, link[rel='modulepreload'], link[rel='stylesheet']").forEach((node) => node.remove());
    const live = [...document.querySelectorAll("canvas")];
    [...clone.querySelectorAll("canvas")].forEach((canvas, i) => {
      if (!images[i]) return canvas.remove();
      const rect = live[i].getBoundingClientRect();
      const img = document.createElement("img");
      img.src = `data:image/png;base64,${images[i]}`;
      img.style.cssText = `width:100%;height:100%;max-width:${rect.width}px;object-fit:contain;display:block`;
      canvas.replaceWith(img);
    });
    const style = document.createElement("style");
    style.textContent = `${css}\n*,*::before,*::after{animation:none!important;transition:none!important}`;
    clone.querySelector("head").append(style);
    return `<!doctype html>\n${clone.outerHTML}`;
  }, images);
}

const browser = await chromium.launch({ channel: "msedge" });
const context = await browser.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 1 });
let scenario = null;
await context.routeWebSocket("**/ws", (ws) => {
  const server = ws.connectToServer();
  server.onMessage((message) => {
    const data = JSON.parse(message);
    if (data.type === "state" && scenario) data.state = SCENARIOS[scenario](data.state);
    ws.send(JSON.stringify(data));
  });
  ws.onMessage((message) => server.send(message));
});
const page = await context.newPage();
for (const name of Object.keys(SCENARIOS)) {
  scenario = name;
  await page.goto(BASE, { waitUntil: "domcontentloaded" });
  await page.waitForSelector(".app");
  await page.evaluate(() => document.fonts.ready);
  if (name === "09-quiz") {
    await page.keyboard.press("3");
    await page.waitForSelector(".quiz-feedback");
  }
  await page.waitForTimeout(name.includes("welcome") ? 1300 : name.includes("studio") || name.includes("workbench") || name.includes("locked") ? 4500 : 1200);
  writeFileSync(`${OUT}${name}.html`, await snapshot(page), "utf8");
  await page.screenshot({ path: `${OUT}${name}.png` });
  console.log("saved", name);
}
await browser.close();
