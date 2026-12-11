import { expect, test } from "@playwright/test";

for (const width of [360, 768, 1280]) {
  test("saved names and removal controls fit at " + width + "px", async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.route("**/api/me", route => route.fulfill({ json: {
      id: "reader", email: "reader@example.com", created_at: "2026-01-01",
    } }));
    const name = "مقهى " + "Cairo".repeat(24);
    await page.route("**/api/auth/favorites?*", route => route.fulfill({ json: {
      items: [{ id: "ce5ba269-e4dd-5ba2-9dfc-b30857169863", name, address: "القاهرة",
        latitude: 30, longitude: 31, rating: null, price_level: null, tags: ["synthetic-demo"] }], next_offset: null,
    } }));
    await page.goto("/favorites");
    const remove = page.getByRole("button", { name: "Remove" });
    await expect(page.getByRole("link", { name })).toBeVisible();
    for (const scale of ["100%", "200%"]) {
      await page.evaluate(size => { document.documentElement.style.fontSize = size; }, scale);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await page.getByRole("link", { name }).focus();
      await page.keyboard.press("Tab");
      await expect(remove).toBeFocused();
      await expect(remove).toBeInViewport({ ratio: 1 });
    }
  });
}
