import { expect, test } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

test("attribution and seeded results remain accessible across the audit breakpoints", async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", route => route.abort());
  await page.goto("/#nearby");
  const sheet = page.getByRole("region", { name: "Nearby cafe list" });
  await expect(sheet.getByRole("listitem").first()).toBeVisible();
  await expect(page.getByText("Street map unavailable. Use the nearby list.")).toBeVisible();
  for (const width of [360, 390, 768, 1024, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    const credit = page.locator(".map-credit");
    await credit.focus();
    await expect(credit).toBeFocused();
    await credit.scrollIntoViewIfNeeded();
    const hit = await credit.evaluate(link => {
      const box = link.getBoundingClientRect();
      const target = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return { accessible: link.contains(target), element: target?.tagName, className: target?.getAttribute("class") };
    });
    expect(hit, `Attribution hit target at ${width}px`).toMatchObject({ accessible: true });
    await page.locator("#nearby").screenshot({ path: join(tmpdir(), `cafe-t25-fallback-${width}.png`), animations: "disabled" });
  }
});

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
