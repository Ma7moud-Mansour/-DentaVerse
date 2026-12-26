import { test, expect } from "./fixtures.js";
import { fork } from "node:child_process";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";

const picker = (page) => page.locator(".jaw-picker");
async function openAtlas(page) {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await expect(picker(page)).toHaveAttribute("data-model-state", "ready", { timeout: 20000 });
}
// The coordinator session is shared, and later tests expect it to start on tooth 16.
test.afterEach(async ({ page }) => {
  await page.unrouteAll();
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/");
  await page.getByRole("button", { name: "Studio", exact: true }).click(); // the workbench has no sidebar
  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await page.getByRole("button", { name: /^Tooth 16,/ }).click();
  await expect(page.locator(".specimen-card h3")).toContainText("FDI 16");
});
/** Sweep the mouse over the jaw and record where each tooth is named. */
async function sweep(page, step = 14) {
  await page.waitForTimeout(900);
  const canvas = page.locator(".jaw-mount canvas");
  await canvas.scrollIntoViewIfNeeded();
  return canvas.evaluate(async (node, step) => {
    const box = node.getBoundingClientRect(), root = node.closest(".jaw-picker"), found = {};
    for (let y = box.top + 4; y < box.bottom; y += step)
      for (let x = box.left + 4; x < box.right; x += step) {
        node.dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: x, clientY: y, pointerType: "mouse", pointerId: 5 }));
        await new Promise((done) => setTimeout(done));
        const fdi = root.dataset.hover;
        if (fdi) (found[fdi] ??= []).push([x, y]);
      }
    return Object.fromEntries(Object.entries(found).map(([fdi, points]) => [fdi, [0, 1].map((i) => points.reduce((sum, p) => sum + p[i], 0) / points.length)]));
  }, step);
}

test("the 3D jaw names every tooth and opens the one that is clicked", async ({ page }) => {
  await openAtlas(page);
  const found = await sweep(page);
  expect(Object.keys(found).length).toBe(32);
  await picker(page).screenshot({ path: "../.review/jaw-open.png" });
  for (const view of ["Upper", "Lower", "Front"]) {
    await page.locator(".jaw-views").getByRole("button", { name: view, exact: true }).click();
    await page.waitForTimeout(900);
    await picker(page).screenshot({ path: `../.review/jaw-${view}.png` });
  }
  await page.locator(".jaw-views").getByRole("button", { name: "Bone" }).click();
  await page.waitForTimeout(300);
  await picker(page).screenshot({ path: "../.review/jaw-bone.png" });
  await page.locator(".jaw-views").getByRole("button", { name: "Lower", exact: true }).click();
  await page.locator(".jaw-views").getByRole("button", { name: "Bone" }).click();
  const [x, y] = (await sweep(page))["36"];
  await page.mouse.move(x, y);
  await expect(page.locator(".jaw-readout")).toContainText("Detailed model with inner layers");
  await page.mouse.down();
  await page.mouse.up();
  await expect(page.getByText("Locate tooth 36")).toBeVisible();
});

test("dragging turns the jaw without opening, and the keyboard opens a scanned tooth", async ({ page }) => {
  await openAtlas(page);
  const canvas = page.locator(".jaw-mount canvas");
  await canvas.scrollIntoViewIfNeeded();
  const box = await canvas.boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height * 0.25);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 90, box.y + box.height * 0.25, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(1300);
  await expect(picker(page)).toBeVisible();
  await page.mouse.move(5, 5);
  await canvas.focus();
  await canvas.press("ArrowUp");
  for (let i = 0; i < 16; i++) await canvas.press("ArrowLeft");
  await expect(picker(page)).toHaveAttribute("data-hover", "18");
  for (let i = 0; i < 3; i++) await canvas.press("ArrowRight");
  await expect(picker(page)).toHaveAttribute("data-hover", "15");
  await expect(page.locator(".jaw-readout")).toContainText("Outer shape from the scan");
  await canvas.press("Enter");
  await expect(page.getByText("Locate tooth 15")).toBeVisible();
  const stage = page.locator(".specimen-stage .specimen");
  await expect(stage).toHaveAttribute("data-model-state", "ready", { timeout: 20000 });
  await expect(stage).toContainText("DentVoxel");
  await page.waitForTimeout(500);
  await stage.screenshot({ path: "../.review/jaw-tooth15.png" });
});

test("the jaw fits a phone and falls back to numbers when it cannot load", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openAtlas(page);
  await page.waitForTimeout(700);
  await picker(page).screenshot({ path: "../.review/jaw-phone.png" });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.route("**/models/jaw/jaw.glb", (route) => route.abort());
  await page.goto("about:blank");
  await page.goto("/");
  await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
  await expect(picker(page)).toHaveAttribute("data-model-state", "failed", { timeout: 20000 });
  await expect(page.getByRole("button", { name: /^Tooth 48,/ })).toBeVisible();
});

test("a synthetic hand points at a tooth, turns the jaw with a held pinch, and opens it with a pinch", async ({ page, request }) => {
  await openAtlas(page);
  await page.locator(".jaw-views").getByRole("button", { name: "Lower", exact: true }).click();
  const target = (await sweep(page))["36"];
  const canvas = page.locator(".jaw-mount canvas");
  const top = (await canvas.boundingBox()).y;
  const signals = JSON.parse(readFileSync(new URL("../../tests/fixtures/hand-signals-synthetic.json", import.meta.url), "utf8"));
  const worker = fork(fileURLToPath(new URL("./synthetic-vision.js", import.meta.url)), [], {
    stdio: ["ignore", "ignore", "pipe", "ipc"],
    windowsHide: true,
    execArgv: [],
  });
  try {
    await expect.poll(async () => (await (await request.get("http://127.0.0.1:8001/api/health")).json()).workers.vision).toBe(true);
    const side = (await (await request.get("http://127.0.0.1:8001/api/state")).json()).vision.dominant_hand;
    const left = side === "right" ? 0.3 : 0.1; // REACH in HandPointer.jsx
    const size = page.viewportSize();
    const show = (pose, [px, py]) => {
      const value = structuredClone(signals[pose].find((h) => h.id === side));
      const x = left + (px / size.width) * 0.6,
        y = 0.16 + (py / size.height) * 0.6;
      const dx = x - value.center.x,
        dy = y - value.center.y;
      value.landmarks.forEach((p) => {
        p.x += dx;
        p.y += dy;
      });
      value.center = { x, y };
      worker.send({ command: "set", value: [value] });
    };
    const pointer = page.locator(".hand-pointer");
    show("open", target);
    await expect(picker(page)).toHaveAttribute("data-hover", "36", { timeout: 5000 });
    show("pinch", target);
    await expect(pointer).toHaveAttribute("data-mode", "pressed");
    show("pinch", [target[0] - 160, target[1]]);
    await page.waitForTimeout(600);
    show("open", [target[0] - 160, target[1]]);
    await page.waitForTimeout(1300);
    await expect(picker(page)).toBeVisible();
    await picker(page).screenshot({ path: "../.review/jaw-hand-turned.png" });
    // Choosing the view again puts the jaw straight.
    await page.locator(".jaw-views").getByRole("button", { name: "Lower", exact: true }).click();
    target[1] += (await canvas.boundingBox()).y - top; // Playwright may scroll to reach the button.
    show("open", target);
    await expect(picker(page)).toHaveAttribute("data-hover", "36", { timeout: 5000 });
    show("pinch", target);
    await expect(pointer).toHaveAttribute("data-mode", "pressed");
    show("open", target);
    await expect(page.getByText("Locate tooth 36")).toBeVisible();
  } finally {
    await new Promise((resolve) => {
      worker.once("exit", resolve);
      worker.kill();
    });
  }
});
