// Declared synthetic sensor events. These prove UI/transport behavior, not human accuracy.
import { test, expect } from "./fixtures.js";
import net from "node:net";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";

async function sensor() {
  const socket = net.createConnection({ host: "127.0.0.1", port: 8767 });
  let buffer = Buffer.alloc(0),
    session,
    epoch = 0,
    timer;
  const image = {
    data: readFileSync(
      new URL("../../tests/fixtures/preview-synthetic.jpg", import.meta.url),
    ).toString("base64"),
    width: 320,
    height: 180,
  };
  const data = {
    object: {
      label: "cup",
      confidence: 0.95,
      cx: 0.65,
      cy: 0.5,
      w: 0.15,
      h: 0.22,
      track_id: 7,
    },
    gaze: { x: 0, y: 0 },
  };
  function write(value) {
    const b = Buffer.from(JSON.stringify(value)),
      h = Buffer.alloc(4);
    h.writeUInt32BE(b.length);
    socket.write(Buffer.concat([h, b]));
  }
  function emit(type, payload) {
    if (session)
      write({
        version: 1,
        source: "vision",
        type,
        event_id: randomUUID(),
        session_id: session,
        timestamp: Date.now() / 1000,
        payload,
      });
  }
  const ready = new Promise((resolve, reject) => {
    socket.on("error", reject);
    socket.on("data", (chunk) => {
      buffer = Buffer.concat([buffer, chunk]);
      while (
        buffer.length >= 4 &&
        buffer.length >= 4 + buffer.readUInt32BE(0)
      ) {
        const n = buffer.readUInt32BE(0),
          p = JSON.parse(buffer.subarray(4, 4 + n));
        buffer = buffer.subarray(4 + n);
        if (p.type === "welcome") {
          session = p.session_id;
          emit("VISION_STATUS", {
            capabilities: {
              source: "synthetic_test",
              yolo: true,
              face_id: true,
              expression: true,
              gaze: true,
            },
          });
          timer = setInterval(
            () =>
              emit("POSE_FRAME", {
                landmarks: [],
                hands: [],
                hand_tracking: true,
                control_epoch: epoch,
                image,
                ...data,
              }),
            80,
          );
          resolve();
        }
        if (p.type === "context") {
          session = p.session_id;
          epoch = p.epoch;
        }
      }
    });
  });
  socket.on("connect", () =>
    write({ type: "hello", source: "vision", version: 1 }),
  );
  await ready;
  return {
    data,
    close() {
      clearInterval(timer);
      socket.end();
    },
  };
}
async function openSpecimen(page, tooth) {
  await page.goto("/");
  await page
    .getByRole("button", { name: "Anatomy atlas", exact: true })
    .click();
  if (tooth) {
    await page.getByRole("button", {name: "Tooth " + tooth + ", available in this activity"}).click();
    await expect(page.locator(".specimen-card h3")).toContainText("FDI " + tooth);
  }
  await page.getByRole("button", { name: "Inspect specimen" }).click();
}

test("interaction lab explains unavailable sensors and fits a phone viewport", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: /Interaction lab/ }).click();
  await expect(
    page.getByRole("complementary", { name: "Interaction lab" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Teach circle" }),
  ).toBeDisabled();
  await expect(
    page.getByText(/Browser camera mode currently supplies hands only/),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("AR circles advance once per loop without teaching, in either direction", async ({page}) => {
  const source = await sensor();
  try {
    await openSpecimen(page, 36);
    await page.getByRole("button", {name:"Surface",exact:true}).click();
    await page.getByRole("button", {name:"AR view",exact:true}).click();
    const view=page.locator(".ar-view");
    await expect(view).toContainText("Move the object in a circle", {timeout:15000});
    const trace=async (direction)=>{
      for(let i=0;i<=24;i++){
        const a=direction*i*Math.PI/12;
        source.data.object.cx=0.5+0.15*Math.cos(a);
        source.data.object.cy=0.5+0.2*Math.sin(a);
        await page.waitForTimeout(135);
      }
    };
    await trace(1);
    await expect(view).toHaveAttribute("data-layer","enamel");
    await trace(-1);
    await expect(view).toHaveAttribute("data-layer","dentin");
    await expect(page.getByRole("button",{name:"Dentin",exact:true})).toHaveAttribute("aria-pressed","true");
    await page.getByRole("button",{name:"Exit AR view",exact:true}).click();
    await trace(1);
    await expect(page.getByRole("button",{name:"Dentin",exact:true})).toHaveAttribute("aria-pressed","true");
  } finally { source.close(); }
});

test("object teaching recognizes a $1 command and the AR background is a valid JPEG", async ({
  page,
}) => {
  const source = await sensor();
  try {
    await openSpecimen(page, 36);
    const surface = page.getByRole("button", {name: "Surface", exact: true});
    await surface.click();
    await expect(surface).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: /Interaction lab/ }).click();
    await expect(
      page.getByRole("button", { name: "Teach circle" }),
    ).toBeEnabled();
    const trace = async () => {
      for (let i = 0; i <= 40; i++) {
        source.data.object.cx = 0.5 + 0.15 * Math.cos((i * Math.PI * 2) / 40);
        source.data.object.cy = 0.5 + 0.15 * Math.sin((i * Math.PI * 2) / 40);
        await page.waitForTimeout(85);
      }
    };
    await page.getByRole("button", { name: "Teach circle" }).click();
    await trace();
    await page
      .getByRole("button", { name: "Save template", exact: true })
      .click();
    await expect(
      page
        .locator(".lab-result")
        .filter({ hasText: /circle · Template saved/ }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: /Recognize object movement/ })
      .click();
    await trace();
    await page.getByRole("button", { name: "Finish & apply" }).click();
    await expect(
      page
        .locator(".lab-result")
        .filter({ hasText: /circle · Next tissue layer/ }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Enamel", exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Close interaction lab" }).click();
    await page.getByRole("button", { name: "AR view", exact: true }).click();
    const image = page.getByAltText("Live camera feed");
    await expect(image).toHaveAttribute("src", /^data:image\/jpeg;base64,/);
    await expect
      .poll(() => image.evaluate((img) => img.complete && img.naturalWidth > 0))
      .toBe(true);
    await expect(page.locator(".ar-view")).toHaveAttribute(
      "data-model-state",
      "ready",
      { timeout: 15000 },
    );
    await expect(page.locator(".ar-view-caption")).toContainText("track 7");
    const object = source.data.object;
    source.data.object = null;
    await expect(page.locator(".ar-view-caption")).toContainText("No target");
    source.data.object = { ...object, cx: 0.7, track_id: 9 };
    await expect(page.locator(".ar-view-caption")).toContainText("track 9");
    await page.screenshot({ path: "../.review/ui/ar-release.png" });
  } finally {
    source.close();
  }
});

test("nine-point gaze calibration produces a screen heatmap and resets on resize", async ({
  page,
}) => {
  const source = await sensor();
  try {
    await openSpecimen(page);
    await page.getByRole("button", { name: /Interaction lab/ }).click();
    await page
      .getByRole("button", { name: "Calibrate gaze", exact: true })
      .click();
    for (let i = 1; i <= 9; i++) {
      const target = page.getByRole("button", {
        name: `Capture gaze target ${i}`,
        exact: true,
      });
      await expect(target).toBeVisible();
      const box = await target.boundingBox(),
        viewport = page.viewportSize();
      source.data.gaze = {
        x: ((box.x + box.width / 2) / viewport.width - 0.5) / 2,
        y: ((box.y + box.height / 2) / viewport.height - 0.5) / 2,
      };
      await target.click();
      if (i < 9)
        await expect(
          page.getByRole("button", {
            name: `Capture gaze target ${i + 1}`,
            exact: true,
          }),
        ).toBeVisible({ timeout: 7000 });
    }
    await expect(
      page.getByRole("dialog", { name: "Gaze calibration" }),
    ).toBeHidden({ timeout: 7000 });
    await page.getByRole("button", { name: "Show screen heatmap" }).click();
    await expect(page.locator(".screen-gaze-grid span")).toHaveCount(81);
    await expect(page.getByText(/Calibrated · fit error/)).toBeVisible();
    await page.screenshot({
      path: "../.review/ui/interaction-lab-release.png",
    });
    await page.setViewportSize({ width: 1100, height: 800 });
    await expect(
      page.getByRole("button", { name: "Calibrate gaze", exact: true }),
    ).toBeVisible();
    await expect(page.locator(".screen-gaze-overlay")).toBeHidden();
  } finally {
    source.close();
  }
});
