import { test, expect } from "./fixtures.js";
import { fork } from "node:child_process";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";

// Synthetic hands over the real TCP → coordinator → WebSocket path; no camera is opened.
const signals = JSON.parse(
  readFileSync(new URL("../../tests/fixtures/hand-signals-synthetic.json", import.meta.url), "utf8"),
);
let side = "right";
function hand(pose, x, y) {
  const value = structuredClone(signals[pose].find((h) => h.id === side));
  const dx = x - value.center.x,
    dy = y - value.center.y;
  value.landmarks.forEach((p) => {
    p.x += dx;
    p.y += dy;
  });
  value.center = { x, y };
  return value;
}
/** The learner's other hand, e.g. holding the iPhone during linking. */
function otherHand(pose, x, y) {
  const value = structuredClone(signals[pose].find((h) => h.id !== side));
  const dx = x - value.center.x,
    dy = y - value.center.y;
  value.landmarks.forEach((p) => {
    p.x += dx;
    p.y += dy;
  });
  value.center = { x, y };
  return value;
}
// Must match REACH in HandPointer.jsx: the preferred hand steers the pointer.
const REACHES = {
  right: { x0: 0.3, x1: 0.9, y0: 0.16, y1: 0.76 },
  left: { x0: 0.1, x1: 0.7, y0: 0.16, y1: 0.76 },
};

function syntheticVision() {
  const worker = fork(fileURLToPath(new URL("./synthetic-vision.js", import.meta.url)), [], {
    stdio: ["ignore", "ignore", "pipe", "ipc"],
    windowsHide: true,
    execArgv: [],
  });
  return {
    set: (value) => worker.send({ command: "set", value }),
    close: () =>
      worker.exitCode !== null
        ? undefined
        : new Promise((resolve) => {
            worker.once("exit", resolve);
            worker.kill();
          }),
  };
}

async function aimAt(page, vision, locator, pose = "open") {
  const box = await locator.boundingBox();
  const size = page.viewportSize();
  const REACH = REACHES[side];
  const x = REACH.x0 + ((box.x + box.width / 2) / size.width) * (REACH.x1 - REACH.x0);
  const y = REACH.y0 + ((box.y + box.height / 2) / size.height) * (REACH.y1 - REACH.y0);
  vision.set([hand(pose, x, y)]);
  return { x, y };
}

test("the hand pointer follows the palm and a pinch clicks", async ({ page, request }) => {
  await page.goto("/");
  const vision = syntheticVision();
  try {
    await expect.poll(async () => (await (await request.get("http://127.0.0.1:8001/api/health")).json()).workers.vision).toBe(true);
    side = (await (await request.get("http://127.0.0.1:8001/api/state")).json()).vision.dominant_hand;
    const target = page.getByRole("button", { name: "Molar quiz", exact: true });
    const point = await aimAt(page, vision, target);
    const pointer = page.locator(".hand-pointer");
    await expect(pointer).not.toHaveClass(/hidden/);
    // The pointer settles over the button and highlights it.
    await expect(target).toHaveClass(/hand-hover/, { timeout: 5000 });
    await expect(pointer).toHaveAttribute("data-mode", "hover");
    // Pinch and release = click.
    vision.set([hand("pinch", point.x, point.y)]);
    await expect(pointer).toHaveAttribute("data-mode", "pressed");
    vision.set([hand("open", point.x, point.y)]);
    await expect(page.getByText(/Question 1 of 8/)).toBeVisible();
    // A fist is not a click.
    const answer = page.locator(".quiz-options button").first();
    const at = await aimAt(page, vision, answer);
    await expect(answer).toHaveClass(/hand-hover/, { timeout: 5000 });
    vision.set([hand("fist", at.x, at.y)]);
    await page.waitForTimeout(600);
    vision.set([hand("open", at.x, at.y)]);
    await page.waitForTimeout(400);
    await expect(page.locator(".quiz-feedback")).toHaveCount(0);
    // Losing the hand hides the pointer.
    vision.set([]);
    await expect(pointer).toHaveClass(/hidden/);
  } finally {
    await vision.close();
  }
});

test("a quick pinch clicks even if the palm shifts, and a pinch moved far is a drag", async ({ page, request }) => {
  await page.goto("/");
  const vision = syntheticVision();
  try {
    await expect.poll(async () => (await (await request.get("http://127.0.0.1:8001/api/health")).json()).workers.vision).toBe(true);
    side = (await (await request.get("http://127.0.0.1:8001/api/state")).json()).vision.dominant_hand;
    const REACH = REACHES[side];
    const target = page.getByRole("button", { name: "Molar quiz", exact: true });
    // A pinch that travels far before it opens is a drag, not a click.
    let point = await aimAt(page, vision, target);
    await expect(target).toHaveClass(/hand-hover/, { timeout: 5000 });
    vision.set([hand("pinch", point.x, point.y)]);
    await expect(page.locator(".hand-pointer")).toHaveAttribute("data-mode", "pressed");
    vision.set([hand("pinch", point.x, point.y + 0.2)]);
    await page.waitForTimeout(500);
    vision.set([hand("open", point.x, point.y + 0.2)]);
    await page.waitForTimeout(500);
    await expect(page.getByText(/Question 1 of 8/)).toHaveCount(0);
    // Start far away, then pinch the moment the button lights up. Real palms shift a little as the
    // fingers close; that must not turn the click into a drag.
    vision.set([hand("open", REACH.x1 - 0.02, REACH.y1 - 0.02)]);
    await page.waitForTimeout(800);
    point = await aimAt(page, vision, target);
    await expect(target).toHaveClass(/hand-hover/, { timeout: 5000 });
    vision.set([hand("pinch", point.x + 0.012, point.y + 0.008)]);
    await page.waitForTimeout(350);
    vision.set([hand("open", point.x + 0.012, point.y + 0.008)]);
    await expect(page.getByText(/Question 1 of 8/)).toBeVisible();
  } finally {
    await vision.close();
  }
});

test("a real-looking slow approach with tremor still clicks on the first pinch", async ({ page, request }) => {
  await page.goto("/");
  const vision = syntheticVision();
  try {
    await expect.poll(async () => (await (await request.get("http://127.0.0.1:8001/api/health")).json()).workers.vision).toBe(true);
    side = (await (await request.get("http://127.0.0.1:8001/api/state")).json()).vision.dominant_hand;
    const REACH = REACHES[side];
    const target = page.getByRole("button", { name: "Molar quiz", exact: true });
    const box = await target.boundingBox();
    const size = page.viewportSize();
    const goal = {
      x: REACH.x0 + ((box.x + box.width / 2) / size.width) * (REACH.x1 - REACH.x0),
      y: REACH.y0 + ((box.y + box.height / 2) / size.height) * (REACH.y1 - REACH.y0),
    };
    // Repeatable tremor of about ±0.002 of the image, like MediaPipe on a real hand.
    let seed = 7;
    const shake = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 0.004;
    const start = { x: goal.x + 0.12, y: goal.y + 0.1 };
    // Fast at first, then slowing down onto the button over about two seconds.
    for (let i = 0; i <= 20; i++) {
      const k = 1 - (1 - i / 20) ** 3;
      vision.set([hand("open", start.x + (goal.x - start.x) * k + shake(), goal.y + (start.y - goal.y) * (1 - k) + shake())]);
      await page.waitForTimeout(100);
    }
    await expect(target).toHaveClass(/hand-hover/, { timeout: 3000 });
    // Pinch at once; the palm keeps trembling and shifts a little as the fingers close.
    for (let i = 0; i < 4; i++) {
      vision.set([hand("pinch", goal.x + 0.006 + shake(), goal.y + 0.004 + shake())]);
      await page.waitForTimeout(100);
    }
    vision.set([hand("open", goal.x + 0.006 + shake(), goal.y + 0.004 + shake())]);
    await expect(page.getByText(/Question 1 of 8/)).toBeVisible({ timeout: 3000 });
  } finally {
    await vision.close();
  }
});

test("a hand holding the phone does not block the other hand's pinch", async ({ page, request }) => {
  await page.goto("/");
  const vision = syntheticVision();
  try {
    await expect.poll(async () => (await (await request.get("http://127.0.0.1:8001/api/health")).json()).workers.vision).toBe(true);
    side = (await (await request.get("http://127.0.0.1:8001/api/state")).json()).vision.dominant_hand;
    const target = page.getByRole("button", { name: "Molar quiz", exact: true });
    const phoneHand = otherHand("fist", side === "right" ? 0.2 : 0.8, 0.7); // fingers wrapped round the phone
    const point = await aimAt(page, vision, target);
    vision.set([hand("open", point.x, point.y), phoneHand]);
    await expect(target).toHaveClass(/hand-hover/, { timeout: 5000 });
    vision.set([hand("pinch", point.x, point.y), phoneHand]);
    await expect(page.locator(".hand-pointer")).toHaveAttribute("data-mode", "pressed");
    vision.set([hand("open", point.x, point.y), phoneHand]);
    await expect(page.getByText(/Question 1 of 8/)).toBeVisible();
  } finally {
    await vision.close();
  }
});

