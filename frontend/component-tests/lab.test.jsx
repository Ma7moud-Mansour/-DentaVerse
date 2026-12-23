import test from "node:test";
import assert from "node:assert/strict";
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { JSDOM } from "jsdom";
import InteractionLab from "../src/InteractionLab.jsx";
import ARView from "../src/ARView.jsx";
import FacePanel from "../src/FacePanel.jsx";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
function fixture(overrides = {}) {
  return {
    capabilities: { source: "none" },
    object_control: { counts: {} },
    screen_gaze: {},
    workers: { vision: false },
    vision: { pose: null },
    session: { screen: "studio", paused: false },
    ...overrides,
  };
}
async function mount(state) {
  const dom = new JSDOM(
    '<!doctype html><html><body><div id="root"></div></body></html>',
    { url: "http://localhost/" },
  );
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.innerWidth = 1280;
  globalThis.innerHeight = 720;
  const calls = [];
  const root = createRoot(document.getElementById("root"));
  await act(async () =>
    root.render(
      <InteractionLab
        state={state}
        send={(...args) => calls.push(args)}
        connected
      />,
    ),
  );
  const buttons = () => [...document.querySelectorAll("button")];
  const click = async (text) => {
    const b = buttons().find(
      (b) =>
        b.textContent.includes(text) || b.getAttribute("aria-label") === text,
    );
    assert.ok(b, `Button ${text} exists`);
    await act(async () => b.click());
    return b;
  };
  const cleanup = async () => {
    await act(async () => root.unmount());
    dom.window.close();
  };
  return { calls, click, buttons, cleanup };
}

test("lab labels unavailable sensors and disables object collection", async () => {
  const f = await mount(fixture());
  try {
    await f.click("Interaction lab");
    assert.match(
      document.body.textContent,
      /Browser camera mode currently supplies hands only/,
    );
    assert.equal(
      f.buttons().find((b) => b.textContent.includes("Teach circle")).disabled,
      true,
    );
  } finally {
    await f.cleanup();
  }
});

test("teach and recognize controls send the correct object commands", async () => {
  const f = await mount(
    fixture({
      capabilities: { yolo: true },
      workers: { vision: true },
      vision: { pose: { timestamp: Date.now() / 1000 } },
      object: { label: "cup", confidence: 0.9, track_id: 3 },
      object_control: { counts: { circle: 1 } },
      session: { screen: "workbench", paused: false },
    }),
  );
  try {
    await f.click("Interaction lab");
    await f.click("Teach circle");
    assert.deepEqual(f.calls.at(-1), [
      "object_template_record",
      { name: "circle" },
    ]);
    await f.click("Recognize object movement");
    assert.deepEqual(f.calls.at(-1), ["object_capture_start"]);
  } finally {
    await f.cleanup();
  }
});

test("capture controls save or cancel the actual current trajectory", async () => {
  const f = await mount(
    fixture({
      object_control: { capturing: true, name: "V", points: 32, counts: {} },
    }),
  );
  try {
    await f.click("Interaction lab");
    await f.click("Save template");
    assert.equal(f.calls.at(-1)[0], "object_capture_stop");
    await f.click("Cancel capture");
    assert.equal(f.calls.at(-1)[0], "object_capture_cancel");
  } finally {
    await f.cleanup();
  }
});

test("gaze calibration renders the correct target and supports keyboard collection", async () => {
  const f = await mount(
    fixture({
      screen_gaze: {
        active: true,
        index: 3,
        target: [0.16, 0.5],
        collecting: false,
      },
    }),
  );
  try {
    assert.equal(
      document.querySelector('[aria-label="Capture gaze target 4"]').style.left,
      "16%",
    );
    await act(async () =>
      window.dispatchEvent(
        new window.KeyboardEvent("keydown", {
          code: "Space",
          key: " ",
          bubbles: true,
        }),
      ),
    );
    assert.equal(f.calls.at(-1)[0], "gaze_calibration_collect");
    await act(async () =>
      window.dispatchEvent(
        new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
      ),
    );
    assert.equal(f.calls.at(-1)[0], "gaze_calibration_cancel");
  } finally {
    await f.cleanup();
  }
});

test("calibrated screen heatmap renders 81 cells, a point and an honest legend", async () => {
  const f = await mount(
    fixture({
      workers: { vision: true },
      vision: { pose: { timestamp: Date.now() / 1000 } },
      screen_gaze: {
        ready: true,
        rmse: 0.02,
        point: { x: 0.4, y: 0.5 },
        heatmap: { grid: Array(81).fill(0.5) },
      },
    }),
  );
  try {
    await f.click("Interaction lab");
    await f.click("Show screen heatmap");
    assert.equal(
      document.querySelectorAll(".screen-gaze-grid span").length,
      81,
    );
    assert.equal(
      document.querySelector(".screen-gaze-overlay i").style.left,
      "40%",
    );
    assert.match(
      document.body.textContent,
      /Fit error is not independent accuracy/,
    );
    await act(async () => window.dispatchEvent(new window.Event("resize")));
    assert.equal(f.calls.at(-1)[0], "gaze_calibration_reset");
  } finally {
    await f.cleanup();
  }
});

test("AR renders a data URL rather than coercing the image object to a string", () => {
  const pose = {
    timestamp: Date.now() / 1000,
    image: { data: "/9j/AA==", width: 640, height: 480 },
  };
  const html = renderToStaticMarkup(
    <ARView pose={pose} specimen={{ label: "Molar" }} />,
  );
  assert.ok(html.includes('src="data:image/jpeg;base64,/9j/AA=="'));
  assert.ok(!html.includes("[object Object]"));
  assert.ok(html.includes("2D tracked anchor"));
});

test("FacePanel distinguishes browser camera, startup loading, missing desktop models, and blocked duplicate enrolment", () => {
  const base = {
    workers: { vision: true },
    profile: { id: "guest", name: "Guest" },
    users: [],
    face: { available: false },
  };
  const browserHtml = renderToStaticMarkup(
    <FacePanel state={{ ...base, capabilities: { source: "browser" } }} send={() => {}} />,
  );
  assert.match(browserHtml, /Browser camera tracks hands only/);
  assert.ok(!browserHtml.includes("Face identification models are missing"));

  const startingHtml = renderToStaticMarkup(
    <FacePanel state={{ ...base, capabilities: { source: "none" } }} send={() => {}} />,
  );
  assert.match(startingHtml, /Starting camera and loading face identification models/);
  assert.ok(!startingHtml.includes("Face identification models are missing"));

  const missingHtml = renderToStaticMarkup(
    <FacePanel state={{ ...base, capabilities: { source: "desktop" } }} send={() => {}} />,
  );
  assert.match(missingHtml, /Face identification models are missing/);

  const blockedHtml = renderToStaticMarkup(
    <FacePanel
      state={{
        ...base,
        capabilities: { source: "desktop" },
        face: {
          available: true,
          enroll: {
            name: "Ali",
            samples: 0,
            target: 5,
            blocked: true,
            message: "This face is already enrolled as Mahmoud.",
          },
        },
      }}
      send={() => {}}
    />,
  );
  assert.match(blockedHtml, /Could not enrol Ali/);
  assert.match(blockedHtml, /already enrolled as Mahmoud/);
  assert.ok(!blockedHtml.includes("face-progress"));
});

import { ObjectCircle } from "../src/objectCircle.js";

function circleFrames(count, seconds, direction=1) {
  return Array.from({ length:count+1 }, (_,i) => {
    const angle=0.8+direction*2*Math.PI*i/count;
    return {
      image:{width:640,height:480}, timestamp:i*seconds/count,
      object:{track_id:3, cx:0.5+0.12*Math.cos(angle), cy:0.5+0.16*Math.sin(angle)},
    };
  });
}

function matches(frames) {
  const detector=new ObjectCircle();
  return frames.filter(pose=>detector.update(pose)).length;
}

test("object circles work clockwise or anticlockwise with sparse repeated detections",()=>{
  for(const direction of [1,-1]){
    const frames=circleFrames(12,9.6,direction);
    assert.equal(matches(frames.flatMap(p=>[p,{...p,timestamp:p.timestamp+0.05}])),1);
    assert.equal(matches(circleFrames(80,8,direction)),1);
  }
});

test("a partial arc, jitter, line, or an interrupted object track cannot advance a layer",()=>{
  const frames=circleFrames(32,4);
  assert.equal(matches(frames.slice(0,26)),0);
  assert.equal(matches(frames.map(p=>({...p,object:{...p.object,cy:0.5}}))),0);
  assert.equal(matches(frames.map(p=>({...p,object:{...p.object,cx:p.object.cx/5,cy:p.object.cy/5}}))),0);
  assert.equal(matches(frames.map((p,i)=>i===15?null:p)),0);
  assert.equal(matches(frames.map((p,i)=>i<15?p:{...p,object:{...p.object,track_id:4}})),0);
  assert.equal(matches(frames.map((p,i)=>i<15?p:{...p,timestamp:p.timestamp+2})),0);
  assert.equal(matches(circleFrames(48,13)),0);
});
