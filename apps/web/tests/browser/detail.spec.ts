import { expect, test } from "@playwright/test";

const id = "00000000-0000-4000-8000-000000000001";
const cafe = { id, name: "Demo · Reading room", address: "Fictional address", tags: ["synthetic-demo"],
  latitude: 30, longitude: 31, rating: null, price_level: null };
test("detail distinguishes missing catalogue data, community ratings and escaped fictional reviews", async ({ page }) => {
  await page.route("**/api/detail?**", r => r.fulfill({ json: cafe }));
  const comment = "Fictional demo review · <strong>Quiet</strong>";
  await page.route("**/api/reviews?**", r => r.fulfill({ json: { review_rating: { count: 1, average: 4 },
    next_offset: null, items: [{ id, rating: 4, comment, created_at: "2026-12-01T12:00:00Z" }] } }));
  await page.goto("/cafes/" + id);
  await expect(page.getByRole("heading", { name: cafe.name })).toBeVisible();
  await expect(page.getByText("Fictional demo café")).toBeVisible();
  await expect(page.getByText("Not listed")).toHaveCount(3);
  await expect(page.getByText(comment, { exact: true })).toBeVisible();
  for (const width of [360, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
});

test("detail and reviews recover independently and report a missing cafe", async ({ page }) => {
  const states = [429, 200, 404];
  await page.route("**/api/detail?**", r => r.fulfill({ status: states.shift(), headers: { "retry-after": "9" }, json: cafe }));
  let failed = false;
  await page.route("**/api/reviews?**", r => {
    const status = failed ? 200 : 503;
    failed = true;
    return r.fulfill({ status, json: { items: [], next_offset: null, review_rating: { average: null, count: 0 } } });
  });
  await page.goto("/cafes/" + id);
  await expect(page.getByText(/9 seconds/)).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText(/temporarily unavailable/)).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("No reviews yet.")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Café not found" })).toBeVisible();
});
