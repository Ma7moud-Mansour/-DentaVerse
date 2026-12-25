import test from "node:test";
import assert from "node:assert/strict";
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { JSDOM } from "jsdom";
import InteractionLab from "../src/InteractionLab.jsx";
import ARView from "../src/ARView.jsx";
import FacePanel from "../src/FacePanel.jsx";
import { LanguageProvider } from "../src/i18n.jsx";
import { VoiceWelcome } from "../src/VoiceAssistant.jsx";
import { createSpeechGate, toPcm16 } from "../src/voice.js";
import * as THREE from "three";
import { createMotionChannel, createPacer } from "../src/motion.js";
import {
  constrainInstrument,
  instrumentClearance,
  positionInstrument,
} from "../src/instruments.js";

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

function bench() {
  const tooth = new THREE.Group();
  tooth.add(new THREE.Mesh(new THREE.SphereGeometry(0.8, 48, 32)));
  const tool = new THREE.Group();
  for (let i = 0; i < 4; i++) tool.add(new THREE.Object3D());
  const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
  camera.position.set(0, 0.1, 7.6);
  const place = (kind, x, y, z) => {
    positionInstrument(tool, kind, { x, y, z }, {}, camera);
    return constrainInstrument(tooth, tool, kind);
  };
  return { tooth, tool, place };
}

test("an instrument pushed through the tooth slides over the surface without jumping", () => {
  for (const kind of ["mirror", "explorer", "probe"]) {
    const { tooth, tool, place } = bench();
    place(kind, 0.95, 0.1, 0);
    let previous = tool.position.clone(),
      touched = false;
    for (let i = 1; i <= 240; i++) {
      tooth.rotation.y = i * 0.01;
      touched = place(kind, 0.95 - i * 0.004, 0.1, -0.3) || touched;
      if (i > 20) {
        const step = tool.position.distanceTo(previous);
        assert.ok(step < 0.2, `${kind} moved ${step.toFixed(3)} in one frame`);
      }
      assert.ok(
        instrumentClearance(tooth, tool, kind) > -0.002,
        `${kind} entered the tooth at frame ${i}`,
      );
      previous = tool.position.clone();
    }
    assert.ok(touched, `${kind} reached the surface`);
  }
});

test("an instrument resting against the tooth comes to a complete stop", () => {
  for (const kind of ["mirror", "explorer", "probe"]) {
    const { tooth, tool, place } = bench();
    // A second lobe forms a groove, where competing contacts used to alternate.
    const lobe = new THREE.Mesh(new THREE.SphereGeometry(0.6, 48, 32));
    lobe.position.set(0.7, 0.5, 0.4);
    tooth.add(lobe);
    place(kind, 0.95, 0.1, 0.8);
    for (let i = 0; i < 40; i++) place(kind, 0.1, 0.1, -0.4);
    const rest = tool.position.clone();
    for (let i = 0; i < 10; i++) {
      assert.equal(place(kind, 0.1, 0.1, -0.4), true);
      assert.equal(tool.userData.unsettled, false, kind);
      assert.ok(tool.position.distanceTo(rest) < 1e-9, `${kind} trembled`);
    }
  }
});

test("a free requested pose is always reached exactly", () => {
  const { tool, place } = bench();
  place("explorer", 0.9, 0, 0);
  place("explorer", 0, 0, -0.5);
  for (let i = 0; i < 12; i++) place("explorer", -1, 0.4, 0.6);
  assert.ok(tool.position.distanceTo(new THREE.Vector3(-1.8, 0.72, 1.86)) < 0.003);
  assert.equal(tool.userData.unsettled, false);
});

test("motion smoothing is steadier than a single filter without adding noticeable lag", () => {
  // A hand moving at one unit per second, sampled by an uneven ~30 fps camera.
  const run = (twoStage) => {
    const pacer = createPacer();
    let time = 0,
      next = 0,
      goal = 0,
      lead = 0,
      shown = 0;
    const speeds = [];
    for (let frame = 0; frame < 900; frame++) {
      time += 1000 / 60;
      if (time >= next) {
        pacer.arrived(time);
        goal = time / 1000;
        next = time + (frame % 3 ? 30 : 45);
      }
      const before = shown;
      if (twoStage) {
        const alpha = pacer.alpha(1 / 60);
        lead += (goal - lead) * alpha;
        shown += (lead - shown) * alpha;
      } else shown += (goal - shown) * (1 - Math.exp(-1 / 60 / 0.035));
      if (frame > 120) speeds.push((shown - before) * 60);
    }
    const mean = speeds.reduce((a, b) => a + b) / speeds.length;
    const ripple = Math.sqrt(
      speeds.reduce((a, b) => a + (b - mean) ** 2, 0) / speeds.length,
    );
    return { ripple, lag: time / 1000 - shown };
  };
  const smooth = run(true),
    single = run(false);
  assert.ok(smooth.ripple < single.ripple * 0.75, JSON.stringify({ smooth, single }));
  assert.ok(smooth.lag < 0.1, JSON.stringify(smooth));
});

test("the motion channel delivers every frame and stops after unsubscribe", () => {
  const channel = createMotionChannel(),
    seen = [];
  const off = channel.subscribe((m) => seen.push(m));
  channel.publish(1);
  channel.publish(2);
  off();
  channel.publish(3);
  assert.deepEqual(seen, [1, 2]);
});

const sound = (level) => new Float32Array(640).fill(level);

test("a quiet room sends no audio, and speech keeps its first sounds", () => {
  const gate = createSpeechGate();
  let sent = 0;
  for (let i = 0; i < 500; i++) sent += gate.push(sound(0.003)).frames.length;
  assert.equal(sent, 0);
  assert.equal(gate.push(sound(0.1)).frames.length, 0);
  const first = gate.push(sound(0.1)).frames;
  assert.equal(first.length, 10); // 400 ms, including what came before the word.
  let ended = 0;
  for (let i = 0; i < 40; i++) ended += gate.push(sound(0.003)).ended ? 1 : 0;
  assert.equal(ended, 1);
});

test("a steady loud fan stops being sent as speech", () => {
  const gate = createSpeechGate();
  let last = 0;
  for (let i = 0; i < 3000; i++)
    if (gate.push(sound(0.05)).frames.length) last = i;
  assert.ok(last < 600, `still sending at frame ${last}`);
  gate.push(sound(0.4));
  assert.ok(gate.push(sound(0.4)).frames.length > 0, "speech over the fan");
});

test("microphone samples convert without wrapping around", () => {
  assert.deepEqual([...toPcm16([0, 1, -1, 2, -2])], [0, 32767, -32767, 32767, -32767]);
});

test("voice start shows where the audio goes at every step", () => {
  for (const [stage, phase, expected] of [
    ["hello", "asking", "Allow the microphone"],
    ["hello", "listening", "Hello DentaVerse"],
    ["hello", "denied", "blocked"],
    ["camera_error", "listening", "did not start"],
  ]) {
    const html = renderToStaticMarkup(
      <LanguageProvider>
      <VoiceWelcome
        state={fixture({ assistant: { available: true, stage } })}
        send={() => {}}
        assistant={{ phase, link: "idle", captions: { learner: "", assistant: "" } }}
      />
      </LanguageProvider>,
    );
    assert.ok(html.includes(expected), `${stage}/${phase}`);
    assert.ok(html.includes("goes to Google Gemini"));
    assert.ok(html.includes("Continue without voice"));
  }
});
