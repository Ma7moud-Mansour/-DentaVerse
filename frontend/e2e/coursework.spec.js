import { test, expect } from "./fixtures.js";

test("five course roles take a question from assignment to release", async ({
  page,
}) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  const panel = page.locator(".coursework");
  async function switchTo(id, title) {
    await click("Preferences");
    await page.getByLabel("Demo profile").selectOption(id);
    await expect(page.locator(".user strong")).toHaveText(title);
    await click("Studio");
    await expect(panel).toBeVisible();
  }
  async function submit(label, text) {
    await panel.getByRole("textbox", { name: label }).fill(text);
    await click(label);
    await expect(
      panel.getByText(text, { exact: false }).first(),
    ).toBeAttached();
  }
  await switchTo("DV-TEACHER-01", "Teaching demonstrator");
  await panel.getByLabel("Exercise tooth").selectOption("fdi_36");
  await submit("Post question", "Count the roots");
  await switchTo("DV-STUDENT-01", "Beginning learner");
  await submit("Submit answer", "Two roots");
  await switchTo("DV-STUDENT-02", "Experienced learner");
  await submit("Send feedback", "Correct count");
  await switchTo("DV-EXAMINER-01", "Examiner");
  await panel.getByLabel("Score out of 10").fill("9");
  await click("Save grade");
  await expect(panel).toContainText("Pending release");
  await switchTo("DV-COORD-01", "Course coordinator");
  await click("Release grade");
  await expect(panel).toContainText("Published");
  await switchTo("DV-STUDENT-01", "Beginning learner");
  await expect(panel).toContainText("9/10");
  await expect(panel.getByRole("textbox")).toHaveCount(0);
});
