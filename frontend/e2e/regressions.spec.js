import { test, expect } from "./fixtures.js";
import net from "node:net";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";

test.beforeEach(async ({ page }) => {
  await page.route(/https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
    route.abort(),
  );
});

test("voice commands pause, resume, and open the gesture guide", async ({
  page,
  request,
}) => {
  await page.addInitScript(() => {
    window.__recognitions = [];
    window.SpeechRecognition = class MockSpeechRecognition {
      constructor() {
        this.lang = "en-US";
        this.continuous = false;
        this.interimResults = false;
        window.__recognitions.push(this);
      }
      start() {}
      stop() {
        this.onend?.();
      }
      abort() {}
      emit(transcript) {
        this.onresult?.({
          results: [[{ transcript }]],
        });
        this.onend?.();
      }
    };
  });

  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await page.getByRole("button", { name: "Inspect specimen" }).click();
  await expect(page.locator(".specimen-stage .specimen")).toHaveAttribute(
    "data-model-state",
    "ready",
    { timeout: 15000 },
  );

  // Voice "pause" pauses the session
  await page.evaluate(() => window.__recognitions.at(-1).emit("pause session"));
  await expect(page.getByRole("dialog")).toBeVisible();
  const pausedState = await (await request.get("http://127.0.0.1:8001/api/state")).json();
  expect(pausedState.session.paused).toBe(true);

  // Voice "resume" calls send("resume") instead of send("pause", { paused: false })
  await page.evaluate(() => window.__recognitions.at(-1).emit("resume"));
  await expect(page.getByRole("dialog")).toBeHidden();
  const resumedState = await (await request.get("http://127.0.0.1:8001/api/state")).json();
  expect(resumedState.session.paused).toBe(false);

  // Voice "gesture guide" navigates to "guide" instead of "setup"
  await page.evaluate(() => window.__recognitions.at(-1).emit("open gesture guide"));
  await expect(
    page.getByRole("heading", { name: "A few gestures. A familiar rhythm." }),
  ).toBeVisible();
});

test("specimen drag stays silent, keyboard preserves roll, hand_swap updates instructions, and wave copy includes Probe", async ({
  page,
  request,
}) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await page.getByRole("button", { name: "Inspect specimen" }).click();
  await expect(page.locator(".specimen-stage .specimen")).toHaveAttribute(
    "data-model-state",
    "ready",
    { timeout: 15000 },
  );

  // Wave instructions list all four cycle states including Probe
  await expect(page.locator(".hand-controls")).toContainText(
    "No instrument → Mirror → Explorer → Probe → No instrument",
  );

  // Set non-zero roll via fine controls, then nudge with ArrowRight and verify roll is preserved
  const rollSlider = page.getByRole("slider", { name: "Roll specimen" });
  await rollSlider.fill("35");
  await expect
    .poll(async () => (await (await request.get("http://127.0.0.1:8001/api/state")).json()).session.rotation.roll)
    .toBe(35);

  const viewerCanvas = page.getByLabel("3D tooth viewer", { exact: true });
  await viewerCanvas.focus();
  await viewerCanvas.press("ArrowRight");
  await expect
    .poll(async () => {
      const s = (await (await request.get("http://127.0.0.1:8001/api/state")).json()).session;
      return s.rotation;
    })
    .toMatchObject({ roll: 35 });

  // Continuous drag must pass silent=true and never show the pending workspace banner
  const box = await viewerCanvas.boundingBox();
  let sawPending = false;
  await page.exposeFunction("__markPending", () => {
    sawPending = true;
  });
  await page.evaluate(() => {
    const observer = new MutationObserver(() => {
      if (document.querySelector(".operation-pending")) window.__markPending();
    });
    observer.observe(document.body, { childList: true, subtree: true });
  });
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.5 + 40, box.y + box.height * 0.5, { steps: 5 });
  await page.mouse.up();
  await page.mouse.wheel(0, -100);
  expect(sawPending).toBe(false);
});

test("ARView renders pose.image object as a real JPEG data URL and viewer reflects hand_swap", async ({
  page,
}) => {
  const socket = net.createConnection({ host: "127.0.0.1", port: 8767 });
  let buffer = Buffer.alloc(0);
  let sessionId;
  let epoch = 0;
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
      if (message.type === "welcome" || message.type === "context") {
        sessionId = message.session_id;
      }
      if (message.type === "context") {
        epoch = message.epoch;
      }
    }
  });

  try {
    write({ type: "hello", source: "vision", version: 1 });
    await expect.poll(() => sessionId).toBeTruthy();

    const image = {
      data: readFileSync(
        new URL("../../tests/fixtures/preview-synthetic.jpg", import.meta.url),
      ).toString("base64"),
      width: 320,
      height: 180,
    };
    const sendFrame = () => emit("POSE_FRAME", { landmarks: [], hands: [], image });
    sendFrame();
    previewTimer = setInterval(sendFrame, 120);

    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
    await page.getByRole("button", { name: "Inspect specimen" }).click();
    await expect(page.locator(".specimen-stage .specimen")).toHaveAttribute(
      "data-model-state",
      "ready",
      { timeout: 15000 },
    );

    await page.getByRole("button", { name: "AR view", exact: true }).click();
    const feed = page.getByRole("img", { name: "Live camera feed", exact: true });
    await expect(feed).toBeVisible();
    await expect(feed).toHaveAttribute("src", /^data:image\/jpeg;base64,/);
    await expect
      .poll(() => feed.evaluate((img) => img.complete && img.naturalWidth === 320))
      .toBe(true);
    await page.getByRole("button", { name: "Exit AR view", exact: true }).click();

    // Verify viewer instructions reflect hand_swap when an instrument is active in hand mode
    const signals = JSON.parse(
      readFileSync(
        new URL("../../tests/fixtures/hand-signals-synthetic.json", import.meta.url),
        "utf8",
      ),
    );
    clearInterval(previewTimer);
    const sendHandFrame = () =>
      emit("POSE_FRAME", {
        landmarks: [],
        hand_tracking: true,
        hands: signals.open,
        control_epoch: epoch,
        image,
      });
    sendHandFrame();
    previewTimer = setInterval(sendHandFrame, 120);
    await page.getByLabel("Active tool").selectOption("mirror");
    await page.getByRole("button", { name: "Enable hand controls", exact: true }).click();
    await expect(page.locator(".viewer-instructions")).toContainText(
      "Left hand: tooth · Right hand: instrument XYZ",
    );
    await page.locator(".hand-controls details summary").click();
    const swapBox = page.getByLabel("Swap which hand rotates the tooth");
    await swapBox.click();
    await expect(swapBox).toBeChecked();
    await expect(page.locator(".viewer-instructions")).toContainText(
      "Right hand: tooth · Left hand: instrument XYZ",
    );
    await swapBox.click();
    await expect(swapBox).not.toBeChecked();
    await expect(page.locator(".viewer-instructions")).toContainText(
      "Left hand: tooth · Right hand: instrument XYZ",
    );
    await page.getByRole("button", { name: "Use mouse & keyboard", exact: true }).click();
  } finally {
    clearInterval(previewTimer);
    socket.destroy();
  }
});

test("browser camera preserves error state and persists across screen navigation", async ({
  page,
}) => {
  await page.addInitScript(() => {
    window.__cameraMode = "deny";
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: () => {
          if (window.__cameraMode === "deny") {
            return Promise.reject(
              new DOMException("Camera permission denied", "NotAllowedError"),
            );
          }
          const canvas = document.createElement("canvas");
          canvas.width = 320;
          canvas.height = 240;
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = "#22332c";
          ctx.fillRect(0, 0, 320, 240);
          return Promise.resolve(canvas.captureStream(15));
        },
      },
    });
  });

  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Session setup", exact: true }).click();
  await page.getByRole("button", { name: "Use this device's camera", exact: true }).click();
  await expect(page.locator(".setup-checks .inline-error")).toContainText(
    "Camera permission denied",
  );
  await expect(
    page.getByRole("button", { name: "Stop browser camera", exact: true }),
  ).toBeDisabled();

  // Switch stub to a synthetic canvas stream and confirm the camera survives navigating away and back
  await page.evaluate(() => {
    window.__cameraMode = "stream";
  });
  await page.getByRole("button", { name: "Use this device's camera", exact: true }).click();
  const stopBtn = page.getByRole("button", { name: "Stop browser camera", exact: true });
  await expect(stopBtn).toBeEnabled({ timeout: 30000 });
  await expect(page.locator(".self-view-video")).toBeVisible();

  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await expect(page.getByRole("heading", { name: "A closer look starts here." })).toBeVisible();

  await page.getByRole("button", { name: "Session setup", exact: true }).click();
  await expect(stopBtn).toBeEnabled();
  await expect(page.locator(".self-view-video")).toBeVisible();

  await stopBtn.click();
  await expect(stopBtn).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Use this device's camera", exact: true }),
  ).toBeEnabled();
});

test("saving layer content without changes does not repeat the extra detail", async ({
  page,
  request,
}) => {
  const content = async () =>
    (await (await request.get("http://127.0.0.1:8001/api/state")).json()).content;
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Preferences", exact: true }).click();
  await page.getByLabel("Demo profile").selectOption("DV-STUDENT-02");
  const discard = page.getByRole("button", { name: "Discard & switch" });
  const user = page.locator(".user strong");
  await expect
    .poll(async () => (await discard.isVisible()) || (await user.textContent()) === "Experienced learner")
    .toBeTruthy();
  if (await discard.isVisible()) await discard.click();
  await expect(user).toHaveText("Experienced learner");
  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await page.getByRole("button", { name: "Inspect specimen" }).click();
  await page.getByRole("button", { name: "Enamel", exact: true }).click();
  await expect.poll(async () => (await content()).layer_title).toBe("Enamel");
  const before = (await content()).layer_text;

  await page.getByRole("button", { name: "Edit this content" }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  const restore = page.getByRole("button", { name: "Reset to default", exact: true });
  await expect(restore).toBeVisible();
  const after = (await content()).layer_text;
  await restore.click();
  await expect(restore).toBeHidden();
  expect(after).toBe(before);
  await page.getByRole("button", { name: "Undo reset to default", exact: true }).click();
  await expect(restore).toBeVisible();
  expect((await content()).layer_text).toBe(before);
  await restore.click();
  await expect(restore).toBeHidden();
});
