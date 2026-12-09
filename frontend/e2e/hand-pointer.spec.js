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
// Must match REACH in HandPointer.jsx: the preferred hand steers the pointer.
const REACHES = {
  right: { x0: 0.34, x1: 0.88, y0: 0.2, y1: 0.72 },
  left: { x0: 0.12, x1: 0.66, y0: 0.2, y1: 0.72 },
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
