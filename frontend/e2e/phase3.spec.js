import { test, expect } from "./fixtures.js";

test("the molar quiz runs eight questions by keyboard and reports a score", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Molar quiz", exact: true }).click();
  await expect(page.getByText(/Question 1 of 8/)).toBeVisible();
  for (let i = 0; i < 8; i++) {
    await expect(page.getByText(new RegExp(`Question ${i + 1} of 8`))).toBeVisible();
    await page.keyboard.press("1");
    await expect(page.locator(".quiz-feedback")).toBeVisible();
    await page.keyboard.press("Enter");
  }
  await expect(page.locator(".quiz-result h1")).toHaveText(/\d+ \/ 8/);
  // Guests are invited to link a phone; identified learners see where it was saved.
  await expect(
    page.getByText(/Link your phone in Session setup|Saved to .*'s results/),
  ).toBeVisible();
  await expect(page.locator(".leaderboard")).toBeVisible();
  await page.getByRole("button", { name: /Play again/ }).click();
  await expect(page.getByText(/Question 1 of 8/)).toBeVisible();
});

test("context chips and the voice toggle are always visible", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".context-chip").first()).toBeVisible();
  const voice = page.locator(".voice-toggle");
  const before = await voice.getAttribute("aria-pressed");
  await voice.click();
  await expect(voice).not.toHaveAttribute("aria-pressed", before);
  await voice.click();
});
