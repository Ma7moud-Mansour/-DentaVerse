import { test, expect } from "./fixtures.js";
import { fork } from "node:child_process";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";
import * as THREE from "three";
import { restJoints } from "../src/virtualHand.js";

const signals = JSON.parse(
  readFileSync(
    new URL(
      "../../tests/fixtures/hand-signals-synthetic.json",
      import.meta.url,
    ),
    "utf8",
  ),
);
const spin = (x, y, z, degrees) =>
  new THREE.Quaternion().setFromAxisAngle(
    new THREE.Vector3(x, y, z).normalize(),
    (degrees * Math.PI) / 180,
  );
// A declared synthetic left hand with real 3D joints; no camera is used.
function left(pose, x, y, turn = new THREE.Quaternion()) {
  const value = structuredClone(signals[pose].find((h) => h.id === "left"));
  value.center = { x, y };
  value.palm_span = 0.17;
  const joints = restJoints(-1);
  if (pose === "fist")
    for (const root of [5, 9, 13, 17]) {
      let angle = 0;
      const lengths = [0, 1, 2].map((k) =>
        joints[root + k + 1].distanceTo(joints[root + k]),
      );
      lengths.forEach((length, k) => {
        angle += [1.3, 1.5, 0.8][k];
        joints[root + k + 1] = joints[root + k]
          .clone()
          .add(
            new THREE.Vector3(
              0,
              Math.cos(angle) * length,
              -Math.sin(angle) * length,
            ),
          );
      });
    }
  value.shape = joints.flatMap((j) => j.toArray().map((v) => +v.toFixed(4)));
  value.orientation = turn.toArray();
  return value;
}

function right(pose, x) {
  const value = structuredClone(signals[pose].find((h) => h.id === "right"));
  value.center = { x, y: 0.5 };
  return value;
}

test("the virtual hand appears, holds the tooth and turns it", async ({
  page,
  request,
}) => {
  const worker = fork(
    fileURLToPath(new URL("./synthetic-vision.js", import.meta.url)),
    [],
    { stdio: ["ignore", "ignore", "ignore", "ipc"], windowsHide: true, execArgv: [] },
  );
  const show = (...hands) => worker.send({ command: "set", value: hands });
  const state = async () =>
    (await request.get("http://127.0.0.1:8001/api/state")).json();
  try {
    show();
    await page.goto("/");
    await page.getByRole("button", { name: "Anatomy atlas", exact: true }).click();
    await page.getByRole("button", { name: "Inspect specimen", exact: true }).click();
    const stage = page.locator(".specimen-stage .specimen");
    await expect(stage).toHaveAttribute("data-model-state", "ready", { timeout: 15000 });
    await page.locator(".specimen-stage").getByRole("button", { name: "Reset view", exact: true }).click();
    await page.getByRole("button", { name: "Reset specimen", exact: true }).click();
    await page.getByLabel("Active tool").selectOption("hand");
    // Another journey may have left the earlier control on.
    const virtualHand = page.getByLabel("Hold the tooth with a virtual hand");
    if ((await virtualHand.isChecked()) !== true) await virtualHand.click();
    await expect.poll(async () => (await state()).session.virtual_hand).toBe(true);
    await page.getByRole("button", { name: "Enable hand controls", exact: true }).click();
    const shot = async (name) => {
      await page.waitForTimeout(900);
      return stage.screenshot({ path: `../.review/ui/vhand-${name}.png` });
    };
    show(left("open", 0.88, 0.6, spin(0, 0, 1, 8)));
    await expect(stage).toHaveAttribute("data-virtual-hand", "shown");
    await shot("1-shown");
    show(left("open", 0.22, 0.55, spin(0, 1, 0, -60)));
    await expect(stage).toHaveAttribute("data-virtual-hand", "near");
    await shot("2-near");
    show(left("fist", 0.22, 0.55, spin(0, 1, 0, -60)));
    await expect(stage).toHaveAttribute("data-virtual-hand", "holding");
    await shot("3-holding");
    expect((await state()).session.rotation.yaw).toBeCloseTo(0, 1);
    show(left("fist", 0.27, 0.5, spin(0, 1, 0, 20)));
    await expect
      .poll(async () => Math.abs((await state()).session.rotation.yaw))
      .toBeGreaterThan(50);
    await shot("4-turned");
    show(left("fist", 0.38, 0.5, spin(0, 0, 1, -65).multiply(spin(0, 1, 0, 20))));
    await shot("5-tipped");
    const held = (await state()).session.rotation;
    show(left("open", 0.27, 0.5, spin(0, 1, 0, 20)));
    await expect(stage).toHaveAttribute("data-virtual-hand", "near");
    await shot("6-released");
    expect((await state()).session.rotation).toEqual(held);
    // Both hands together: the instrument hand is not a pointer while it holds, wherever it travels.
    await page.getByLabel("Active tool").selectOption("mirror");
    await expect.poll(async () => (await state()).session.tool).toBe("mirror");
    const pointer = page.locator(".hand-pointer");
    const turn = spin(0, 1, 0, 20);
    show(left("open", 0.27, 0.5, turn), right("open", 0.55));
    await expect(pointer).toHaveAttribute("data-mode", "grab");
    show(left("fist", 0.27, 0.5, turn), right("pinch", 0.55));
    await expect.poll(async () => (await state()).hand_control.phase).toBe("bimanual");
    await expect(pointer).toHaveAttribute("data-mode", "hidden");
    const placed = (await state()).session.tool_position.x;
    show(left("fist", 0.27, 0.5, turn), right("pinch", 0.86)); // Over the side panel.
    await expect
      .poll(async () => (await state()).session.tool_position.x)
      .toBeGreaterThan(placed + 0.2);
    await page.waitForTimeout(600);
    expect((await state()).hand_control.phase).toBe("bimanual");
    expect((await state()).session.tool).toBe("mirror");
    await expect(pointer).toHaveAttribute("data-mode", "hidden");
    await shot("7-both");
    show();
    await expect(stage).toHaveAttribute("data-virtual-hand", "hidden");
    // The earlier control stays available as a setting.
    await page.getByText("Hand gestures", { exact: true }).click();
    await page.getByLabel("Hold the tooth with a virtual hand").click();
    await expect.poll(async () => (await state()).session.virtual_hand).toBe(false);
    show(left("open", 0.33, 0.55));
    await page.waitForTimeout(500);
    await expect(stage).toHaveAttribute("data-virtual-hand", "hidden");
    await page.getByLabel("Hold the tooth with a virtual hand").click();
    await expect.poll(async () => (await state()).session.virtual_hand).toBe(true);
    await page.getByRole("button", { name: "Use mouse & keyboard", exact: true }).click();
    await page.locator(".specimen-stage").getByRole("button", { name: "Reset view", exact: true }).click();
    await page.getByRole("button", { name: "Reset specimen", exact: true }).click();
  } finally {
    worker.kill();
  }
});
