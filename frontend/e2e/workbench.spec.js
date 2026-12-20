import { test, expect } from "./fixtures.js";
import net from "node:net";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";

test.beforeEach(async ({ page }) => {
  // Verify the local application without waiting for an optional font network.
  await page.route(/https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
    route.abort(),
  );
});

test("manual learning flow saves a reflection and switches context without sharing notes", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: /Knowledge,/ })).toBeVisible();
  await expect(page.locator(".hero-specimen .specimen")).toHaveAttribute(
    "data-model-state",
    "ready",
    { timeout: 15000 },
  );
  await page.screenshot({ path: "../.review/ui/studio.png", fullPage: true });
  await page.getByRole("button", { name: "Preferences", exact: true }).click();
  await page.getByLabel("Demo profile").selectOption("DV-STUDENT-01");
  const dialog = page.getByRole("dialog");
  // The server sends the confirmation asynchronously; an immediate isVisible races it.
  await expect
    .poll(
      async () =>
        (await dialog.isVisible()) ||
        (await page.locator(".user strong").textContent()) ===
          "Beginning learner",
    )
    .toBeTruthy();
  if (await dialog.isVisible())
    await page.getByRole("button", { name: "Discard & switch" }).click();
  await expect(page.locator(".user strong")).toHaveText("Beginning learner");
  await page
    .getByRole("button", { name: "Anatomy atlas", exact: true })
    .click();
  await page.screenshot({ path: "../.review/ui/atlas.png", fullPage: true });
  await page
    .getByPlaceholder("Search by tooth name or FDI number")
    .fill("unknown tooth");
  await expect(
    page.getByRole("heading", { name: "No specimen matches that search." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Clear search" }).click();
  await page.getByRole("button", { name: "Inspect specimen" }).click();
  await expect(
    page.getByRole("heading", { name: "Maxillary first molar (FDI 16)", exact: true }),
  ).toBeVisible();
  await expect(page.locator("canvas")).toBeVisible();
  await expect(page.locator(".specimen-stage .specimen")).toHaveAttribute(
    "data-model-state",
    "ready",
    { timeout: 15000 },
  );
  await page.screenshot({
    path: "../.review/ui/workbench.png",
    fullPage: true,
  });
  const rotation = page.getByRole("slider", { name: "Turn specimen" });
  await rotation.focus();
  for (let i = 0; i < 10; i++) await rotation.press("ArrowRight");
  await page.getByRole("button", { name: "Dentin", exact: true }).click();
  await expect(
    page.getByText("Dentin lies beneath enamel", { exact: false }),
  ).toBeVisible();
  await page.getByLabel("Active tool").selectOption("mirror");
  await page.getByRole("slider", { name: "Tool horizontal position" }).focus();
  await page
    .getByRole("slider", { name: "Tool horizontal position" })
    .press("ArrowLeft");
  await page.getByRole("button", { name: "Confirm mirror placement" }).click();
  await page.getByRole("button", { name: "Pause session" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Resume session" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await page
    .locator(".specimen-stage")
    .getByRole("button", { name: "Reset view", exact: true })
    .click();
  await page.getByRole("button", { name: "Keep working" }).click();
  await page.getByRole("button", { name: "Finish & review" }).click();
  const note = `Molar reflection ${Date.now()}`;
  await page.getByLabel("Reflect before you move on").fill(note);
  await page.getByRole("button", { name: "Save reflection" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Reflection saved" }),
  ).toBeVisible();
  await page.screenshot({ path: "../.review/ui/review.png", fullPage: true });
  await page.getByRole("button", { name: "Open journal" }).click();
  await expect(page.getByText(note, { exact: true })).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText(note, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Preferences", exact: true }).click();
  await page.getByLabel("Demo profile").selectOption("DV-STUDENT-02");
  await expect(page.getByRole("heading", { name: /Knowledge,/ })).toBeVisible();
  await page.getByRole("button", { name: "Preferences", exact: true }).click();
  await expect(
    page.getByText("Explore structure and relationships", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Session journal", exact: true })
    .click();
  await expect(page.getByText(note, { exact: true })).toBeHidden();
  await page.getByRole("button", { name: "Preferences", exact: true }).click();
  await page.getByLabel("Demo profile").selectOption("DV-STUDENT-01");
  await expect(page.getByRole("heading", { name: /Knowledge,/ })).toBeVisible();
  await page
    .getByRole("button", { name: "Session journal", exact: true })
    .click();
  await expect(page.getByText(note, { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("mouse drag rotates, wheel zooms, and the instrument can be dragged", async ({
  page,
  request,
}) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page
    .getByRole("button", { name: "Anatomy atlas", exact: true })
    .click();
  await page.getByRole("button", { name: "Inspect specimen" }).click();
  const viewer = page.locator(".specimen-stage .specimen");
  await expect(viewer).toHaveAttribute("data-model-state", "ready", {
    timeout: 15000,
  });
  const asset = await request.get("/models/maxillary-first-molar-left.glb");
  expect(asset.ok()).toBe(true);
  const body = await asset.body();
  expect(body.subarray(0, 4).toString()).toBe("glTF");
  expect(body.length).toBeGreaterThan(1000000);
  const session = async () =>
    (await (await request.get("/api/state")).json()).session;
  const before = await session();
  const box = await page
    .getByLabel("3D tooth viewer", { exact: true })
    .boundingBox();
  await page.mouse.move(box.x + box.width * 0.46, box.y + box.height * 0.44);
  await page.mouse.down();
  await page.mouse.move(
    box.x + box.width * 0.46 + 95,
    box.y + box.height * 0.44 + 25,
    { steps: 10 },
  );
  await page.mouse.up();
  await expect
    .poll(async () =>
      Math.abs((await session()).rotation.yaw - before.rotation.yaw),
    )
    .toBeGreaterThan(20);
  const turned = await session();
  await page.mouse.wheel(0, -160);
  await expect
    .poll(async () => (await session()).zoom)
    .toBeGreaterThan(turned.zoom);
  await page.getByLabel("Active tool").selectOption("mirror");
  const handle = page.getByRole("button", { name: "Drag selected instrument" });
  await expect(handle).toBeVisible();
  const toolBefore = (await session()).tool_position;
  const grip = await handle.boundingBox();
  await page.mouse.move(grip.x + grip.width / 2, grip.y + grip.height / 2);
  await page.mouse.down();
  await page.mouse.move(
    grip.x + grip.width / 2 - 70,
    grip.y + grip.height / 2 - 40,
    { steps: 10 },
  );
  await page.mouse.up();
  await expect
    .poll(async () =>
      Math.abs((await session()).tool_position.x - toolBefore.x),
    )
    .toBeGreaterThan(0.1);
  await expect
    .poll(async () =>
      Math.abs((await session()).tool_position.y - toolBefore.y),
    )
    .toBeGreaterThan(0.1);
  await page.screenshot({
    path: "../.review/ui/mouse-controls.png",
    fullPage: true,
  });
  const final = await session();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(viewer).toHaveAttribute("data-model-state", "ready", {
    timeout: 15000,
  });
  const retained = await session();
  expect(retained.rotation).toEqual(final.rotation);
  expect(retained.tool_position).toEqual(final.tool_position);
  expect(retained.zoom).toEqual(final.zoom);
  await page.getByRole("button", { name: "Pause session" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  const frozen = await session();
  await page.mouse.move(box.x + box.width * 0.2, box.y + box.height * 0.3);
  await page.mouse.wheel(0, -200);
  expect((await session()).zoom).toEqual(frozen.zoom);
  await page.getByRole("button", { name: "Use manual controls" }).click();
  await page
    .locator(".specimen-stage")
    .getByRole("button", { name: "Reset view", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Reset specimen", exact: true })
    .click();
  await expect
    .poll(async () => (await session()).rotation)
    .toEqual({ yaw: 0, pitch: 0, roll: 0 });
  await expect.poll(async () => (await session()).zoom).toBe(1);
  await page.getByLabel("3D tooth viewer", { exact: true }).focus();
  await page.getByLabel("3D tooth viewer", { exact: true }).press("ArrowRight");
  await expect.poll(async () => (await session()).rotation.yaw).toBe(5);
  const keyPosition = (await session()).tool_position.x;
  await page.getByRole("button", { name: "Drag selected instrument" }).focus();
  await page
    .getByRole("button", { name: "Drag selected instrument" })
    .press("ArrowLeft");
  await expect
    .poll(async () => (await session()).tool_position.x)
    .toBeCloseTo(keyPosition - 0.1);
  await page.screenshot({
    path: "../.review/ui/molar-fixed.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Studio", exact: true }).click();
});

test("essential navigation fits a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(
    page.getByRole("button", { name: "Studio", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Studio", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Knowledge,/ })).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1,
  );
  expect(overflow).toBe(false);
  await page.screenshot({
    path: "../.review/ui/mobile-studio.png",
    fullPage: true,
  });
});

test("synthetic sensor coordinates drive calibration, capture feedback and tracking recovery", async ({
  page,
}) => {
  // Explicit protocol fixture, not a camera recording or accuracy evaluation.
  const socket = net.createConnection({ host: "127.0.0.1", port: 8767 });
  let buffer = Buffer.alloc(0),
    sessionId,
    epoch;
  const commands = [];
  let previewTimer;
  const write = (message) => {
    const body = Buffer.from(JSON.stringify(message));
    const header = Buffer.alloc(4);
    header.writeUInt32BE(body.length);
    socket.write(Buffer.concat([header, body]));
  };
  const emit = (type, payload) =>
    write({
      version: 1,
      source: "vision",
      type,
      payload,
      session_id: sessionId,
      timestamp: Date.now() / 1000,
      event_id: randomUUID(),
    });
  socket.on("data", (data) => {
    buffer = Buffer.concat([buffer, data]);
    while (buffer.length >= 4 && buffer.length >= 4 + buffer.readUInt32BE(0)) {
      const length = buffer.readUInt32BE(0);
      const message = JSON.parse(buffer.subarray(4, length + 4).toString());
      buffer = buffer.subarray(length + 4);
      if (message.type === "welcome" || message.type === "context")
        sessionId = message.session_id;
      if (message.type === "context") epoch = message.epoch;
      if (message.type === "command") {
        commands.push(message);
        if (message.command === "shutdown") {
          clearInterval(previewTimer);
          socket.end();
        }
      }
    }
  });
  try {
    write({ type: "hello", source: "vision", version: 1 });
    await expect.poll(() => sessionId).toBeTruthy();
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page
      .getByRole("button", { name: "Session setup", exact: true })
      .click();
    // The local Python camera worker's controls (incl. "Stop camera") sit inside a
    // collapsed <details>, demoted below the browser-camera-bridge's own buttons.
    await page.getByText("Use a local Python camera worker instead").click();
    await expect(
      page.getByRole("button", { name: "Stop camera", exact: true }),
    ).toBeEnabled();
    await page.getByLabel("Preferred hand").selectOption("left");
    await expect.poll(() => commands.at(-1)?.command).toBe("vision_hand");
    expect(commands.at(-1).payload.hand).toBe("left");
    emit("TRACKING_STATUS", { status: "ready" });
    emit("VISION_STATUS", {
      calibrated: false,
      dominant_hand: "left",
      template_counts: {},
    });
    const points = Array.from({ length: 33 }, (_, i) => ({
      x: 0.25 + (i % 6) * 0.08,
      y: 0.15 + Math.floor(i / 6) * 0.12,
      visibility: 0.95,
    }));
    const image = {
      data: readFileSync(
        new URL("../../tests/fixtures/preview-synthetic.jpg", import.meta.url),
      ).toString("base64"),
      width: 320,
      height: 180,
    };
    let previewPayload = {
      landmarks: points,
      trail: [],
      capture_points: 0,
      image,
    };
    const preview = () => emit("POSE_FRAME", previewPayload);
    preview();
    previewTimer = setInterval(preview, 100);
    await expect(
      page.getByRole("img", { name: "Live body skeleton", exact: true }),
    ).toBeVisible();
    await expect(page.locator(".pose-preview")).toHaveAttribute(
      "data-live-joints",
      "33",
    );
    const video = page.getByRole("img", {
      name: "Live camera video",
      exact: true,
    });
    await expect(video).toBeVisible();
    await expect
      .poll(() =>
        video.evaluate((img) => img.complete && img.naturalWidth === 320),
      )
      .toBe(true);
    const alignment = await video.evaluate((img) => {
      const picture = img.getBoundingClientRect(),
        overlay = img.parentElement
          .querySelector("svg")
          .getBoundingClientRect();
      return (
        Math.abs(picture.width - overlay.width) +
        Math.abs(picture.height - overlay.height) +
        Math.abs(picture.x - overlay.x) +
        Math.abs(picture.y - overlay.y)
      );
    });
    expect(alignment).toBeLessThan(1);
    const signals = JSON.parse(
      readFileSync(
        new URL(
          "../../tests/fixtures/hand-signals-synthetic.json",
          import.meta.url,
        ),
        "utf8",
      ),
    );
    previewPayload = {
      ...previewPayload,
      hand_tracking: true,
      hands: signals.open,
    };
    preview();
    await expect(page.locator(".pose-preview")).toHaveAttribute(
      "data-live-hands",
      "2",
    );
    await expect(
      page.getByRole("img", { name: "Live hand skeletons", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByTestId("skeleton-left").locator("circle"),
    ).toHaveCount(21);
    await expect(
      page.getByTestId("skeleton-right").locator("circle"),
    ).toHaveCount(21);
    await expect(
      page.getByTestId("hand-left").getByText("Open palm", { exact: true }),
    ).toBeVisible();
    await expect(page.locator(".pose-joint")).toHaveCount(0);
    await page.getByRole("button", { name: "Both", exact: true }).click();
    await expect(page.locator(".pose-joint, .pose-wrist")).toHaveCount(33);
    await page.getByRole("button", { name: "Body", exact: true }).click();
    await expect(page.locator(".hand-skeleton")).toHaveCount(0);
    await page.getByRole("button", { name: "Hands", exact: true }).click();
    previewPayload.hands = [signals.fist[0], signals.pinch[1]];
    preview();
    await expect(
      page.getByTestId("hand-left").getByText("Closed fist", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByTestId("hand-right").getByText("Pinch", { exact: true }),
    ).toBeVisible();
    previewPayload.hands = [];
    preview();
    await expect(page.locator(".hand-skeleton")).toHaveCount(0);
    await expect(
      page.getByTestId("hand-left").getByText("Not visible", { exact: true }),
    ).toBeVisible();
    await expect(video).toBeVisible();
    previewPayload.hands = signals.open;
    preview();
    await page
      .getByRole("button", { name: "Calibrate position", exact: true })
      .click();
    await expect.poll(() => commands.at(-1)?.command).toBe("vision_calibrate");
    emit("VISION_STATUS", {
      calibrated: false,
      calibration_status: "collecting",
      calibration_progress: 0.4,
      dominant_hand: "left",
    });
    await expect(
      page.getByRole("progressbar", { name: "Calibration progress" }),
    ).toHaveAttribute("value", "0.4");
    emit("VISION_STATUS", {
      calibrated: true,
      calibration_status: "ready",
      calibration_progress: 1,
      dominant_hand: "left",
    });
    await page
      .getByRole("button", { name: "Enter with gestures", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Preferences", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Record V (0)", exact: true })
      .click();
    await expect.poll(() => commands.at(-1)?.command).toBe("template_record");
    emit("VISION_STATUS", {
      calibrated: true,
      capturing: true,
      capture_name: "V",
      dominant_hand: "left",
    });
    previewPayload = {
      landmarks: points,
      image,
      hand_tracking: true,
      hands: signals.open,
      trail: [
        [0.3, 0.3],
        [0.5, 0.7],
        [0.7, 0.3],
      ],
      capture_points: 24,
      capture_elapsed: 1.5,
    };
    preview();
    await expect(
      page.getByRole("status").filter({ hasText: "Recording V · 24 samples" }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Record circle (0)", exact: true }),
    ).toBeDisabled();
    await page.screenshot({
      path: "../.review/ui/synthetic-skeleton-capture.png",
      fullPage: true,
    });
    await page.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect.poll(() => commands.at(-1)?.command).toBe("capture_cancel");
    emit("VISION_STATUS", {
      calibrated: true,
      capturing: false,
      dominant_hand: "left",
    });
    emit("TRACKING_STATUS", { status: "lost" });
    await expect(page.getByRole("dialog")).toBeVisible();
    expect(epoch).toBeGreaterThan(0);
    await page
      .getByRole("button", { name: "Use manual controls", exact: true })
      .click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await page
      .getByRole("button", { name: "Session setup", exact: true })
      .click();
    // Re-navigating remounts the collapsed <details>; expand it again.
    await page.getByText("Use a local Python camera worker instead").click();
    await page
      .getByRole("button", { name: "Stop camera", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "Start camera", exact: true }),
    ).toBeEnabled();
    await expect(
      page.getByRole("img", { name: "Live camera video", exact: true }),
    ).toBeHidden();
    await page.getByRole("button", { name: "Studio", exact: true }).click();
  } finally {
    clearInterval(previewTimer);
    socket.destroy();
  }
});

test("atlas tooth map updates the preview specimen, and the logo returns to Studio", async ({
  page,
}) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.locator(".hero-specimen .specimen")).toHaveAttribute(
    "data-model-state",
    "ready",
    { timeout: 15000 },
  );
  await page
    .getByRole("button", { name: "Anatomy atlas", exact: true })
    .click();
  const preview = page.locator(".specimen-card .specimen");
  await expect(preview).toHaveAttribute("data-model-state", "ready", {
    timeout: 15000,
  });
  const heading = page.locator(".specimen-card h3");
  // Pin a known starting tooth rather than trusting whatever the shared
  // backend session was last left on by another test -- the global session
  // (one process-wide state for every connection) means the atlas's default
  // selection isn't guaranteed to be tooth 16 when this test runs.
  await page
    .getByRole("button", { name: "Tooth 17, available in this activity" })
    .click();
  await expect(preview).toHaveAttribute("data-model-state", "ready", {
    timeout: 15000,
  });
  await expect(heading).toHaveText("Maxillary second molar");
  await page
    .getByRole("button", { name: "Tooth 12, available in this activity" })
    .click();
  // Switching models drops back to "loading" before the new one is ready --
  // this is exactly what the preview silently failed to do when the atlas
  // preview card wasn't given the selected specimen at all.
  await expect(preview).toHaveAttribute("data-model-state", "ready", {
    timeout: 15000,
  });
  await expect(heading).toHaveText("Maxillary lateral incisor");

  await page.locator(".sidebar .logo").click();
  await expect(page.getByRole("heading", { name: /Knowledge,/ })).toBeVisible();
});
