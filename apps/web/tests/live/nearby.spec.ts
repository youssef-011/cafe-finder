import { expect, test } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

test("the seeded nearby list keeps its results when switching views", async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", route => route.abort());
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/#nearby");
  const rows = page.getByRole("region", { name: "Nearby cafe list" }).getByRole("listitem");
  await expect(rows.first()).toBeVisible();
  const names = await rows.getByRole("link").evaluateAll(links => links.map(link => link.getAttribute("aria-label")));
  expect(names.length).toBeGreaterThan(1);
  await page.locator("#nearby").screenshot({ path: join(tmpdir(), "cafe-t23-desktop.png"), animations: "disabled" });
  await page.setViewportSize({ width: 360, height: 800 });
  const toggle = page.getByRole("button", { name: "Show full list" });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Show map and list" })).toBeFocused();
  expect(await rows.getByRole("link").evaluateAll(links => links.map(link => link.getAttribute("aria-label")))).toEqual(names);
  await page.screenshot({ path: join(tmpdir(), "cafe-t23-mobile.png"), animations: "disabled" });
});
