import { test, expect } from "./fixtures.js";

test("36 uses aligned authored tissues and supports both instruments", async ({
  page,
}) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Anatomy atlas");
  await page.getByPlaceholder("Search by tooth name or FDI number").fill("36");
  await click("Tooth 36, available in this activity");
  await expect(page.locator(".specimen-card h3")).toContainText("FDI 36");
  await page.getByPlaceholder("Search by tooth name or FDI number").clear();
  await click("Inspect specimen");
  await expect(page.getByText("Locate tooth 36")).toBeVisible();
  const stage = page.locator(".specimen-stage .specimen");
  await expect(stage).toHaveAttribute("data-model-state", "ready", {
    timeout: 20000,
  });
  await expect(stage).toContainText("Modeled tissues");
  await page.locator(".specimen-stage").getByRole("button", { name: "Reset view" }).click();
  await click("Reset specimen");
  await page.getByLabel("Active tool").selectOption("hand");
  for (const layer of ["Surface", "Enamel", "Dentin", "Pulp"]) {
    await click(layer);
    await expect(
      page.getByRole("button", { name: layer, exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
    await stage.screenshot({ path: "../.review/36-" + layer + ".png" });
  }
  await click("Surface");
  for (const tool of ["explorer", "mirror"]) {
    await page.getByLabel("Active tool").selectOption(tool);
    await page.getByLabel("Drag selected instrument").press("ArrowRight");
    if (tool === "explorer") {
      const horizontal = page.getByRole("slider", {
        name: "Tool horizontal position",
      });
      const handle = page.getByLabel("Drag selected instrument");
      await expect(horizontal).toHaveValue("0.8");
      for (let step = 7; step >= 1; step--) {
        await handle.press("ArrowLeft");
        await expect(horizontal).toHaveValue(String(step / 10));
      }
      await click("Touch visible surface");
      await expect(page.getByLabel("Instrument feedback")).toHaveAttribute(
        "data-probe",
        "contact",
      );
    }
    await stage.screenshot({ path: "../.review/36-" + tool + ".png" });
  }
  await click("Confirm mirror placement");
  await click("Back to atlas");
  await click("Tooth 16, available in this activity");
  await expect(page.locator(".specimen-card h3")).toContainText("FDI 16");
});
