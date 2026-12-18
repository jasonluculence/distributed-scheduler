const { test, expect } = require("@playwright/test");
test("a replacement worker can still complete after a stale response", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("Run late worker demo").click();
  await expect(page.getByText(/A \/ done \/ rejected/)).toBeVisible();
  if (process.env.CAPTURE)
    await page.screenshot({ path: "preview.png", fullPage: true });
  await page.getByRole("button", { name: "Complete", exact: true }).click();
  await expect(page.getByRole("cell", { name: "25" })).toBeVisible();
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  await expect(page.getByRole("cell", { name: "batch-2" })).toBeVisible();
});
