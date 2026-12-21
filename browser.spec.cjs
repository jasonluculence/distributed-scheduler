const { test, expect } = require("@playwright/test");
test("submit, wait for a separate worker, reload and check duplicate protection", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByText("No jobs submitted.")).toBeVisible();
  await page.getByLabel("Job ID").fill("daily");
  await page.getByLabel("Integers").fill("8, 2, 5");
  await page.getByText("Submit job").click();
  await expect(page.locator("pre")).toContainText('"median": 5', {
    timeout: 15000,
  });
  await expect(page.getByText(/claimed by worker-/)).toBeVisible();
  await page.reload();
  await expect(page.locator("pre")).toContainText('"total": 15');
  if (process.env.CAPTURE) {
    await page.screenshot({ path: "preview.png", fullPage: true });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("h1")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByLabel("Job ID").fill("daily");
  await page.getByLabel("Integers").fill("4");
  await page.getByText("Submit job").click();
  await expect(page.getByRole("alert")).toContainText("Conflicting");
});
test("latency report", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Operation").selectOption("latency");
  await page.getByLabel("Priority").selectOption("2");
  await page.getByLabel("Budget (ms)").fill("300");
  await page.getByLabel("Request latencies").fill("121,302,751,80");
  await page.getByText("Submit job").click();
  await expect(
    page.locator("pre").filter({ hasText: '"p95_ms": 751' }),
  ).toBeVisible({ timeout: 15000 });
});
