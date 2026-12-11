import { expect, test } from "@playwright/test";

const cafe = { id: "one", name: "Demo · Lantern Reading Room", address: "Zamalek, Cairo",
  latitude: 30.064, longitude: 31.22, distance_m: 80, tags: ["synthetic-demo", "quiet"], price_level: null, rating: null };
test.beforeEach(async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", route => route.abort());
});

test("a keyboard user can select either café at identical coordinates", async ({ page }) => {
  await page.route("**/api/nearby?**", route => route.fulfill({ json: {
    items: [cafe, { ...cafe, id: "two", name: "Second fictional café" }], next_offset: null,
  } }));
  await page.goto("/#nearby");
  const cluster = page.getByRole("button", { name: "Choose from 2 nearby cafés" });
  await cluster.focus();
  await page.keyboard.press("Enter");
  const chooser = page.getByRole("dialog");
  await expect(chooser).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(cluster).toBeFocused();
  await cluster.press("Space");
  await chooser.getByRole("button", { name: /Second fictional café/ }).click();
  await expect(chooser).not.toBeVisible();
  await expect(page.locator(".cafe-row").nth(1)).toHaveAttribute("aria-pressed","true");
  await expect(cluster).toHaveAttribute("aria-pressed","true");
});

for (const reducedMotion of ["no-preference", "reduce"] as const) {
  test("nearby motion, keyboard control and route navigation with " + reducedMotion, async ({ page }) => {
    const enabled = reducedMotion === "no-preference";
    await page.emulateMedia({ reducedMotion });
    await page.setViewportSize({ width: 360, height: 800 });
    await page.route("**/api/nearby?**", route => route.fulfill({ json: {
      items: [cafe, { ...cafe, id: "two", name: "Second demo café" }], next_offset: null,
    } }));
    await page.goto("/#nearby");
    const sheet = page.getByRole("region", { name: "Nearby cafe list" });
    const row = sheet.getByRole("listitem").nth(1);
    await expect(row).toHaveCSS("animation-name", enabled ? "nearby-row-enter" : "none");
    if (enabled) await expect(row).toHaveCSS("animation-delay", "0.02s");
    await expect(sheet).toHaveCSS("animation-name", "none");
    const toggle = page.getByRole("button", { name: /Show (full list|map and list)/ });
    await toggle.focus();
    await page.keyboard.press("Enter");
    await expect(sheet).toHaveCSS("animation-name", enabled ? "sheet-expand" : "none");
    await expect(toggle).toBeFocused();
    await page.keyboard.press("Space");
    await expect(sheet).toHaveCSS("animation-name", enabled ? "sheet-return" : "none");
    await expect(toggle).toHaveAttribute("aria-pressed", "false");
    await page.setViewportSize({ width: 1280, height: 900 });
    await expect(sheet).toHaveCSS("animation-name", "none");
    await sheet.getByRole("link").first().click();
    await expect(page).toHaveURL(/\/cafes\/one$/);
    await expect(page.locator(".page-entrance")).toHaveCSS("animation-name", enabled ? "page-enter" : "none");
  });
}

test("phone sheet, accessible selection, attribution, paging and full list work without tiles", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const queries: URLSearchParams[] = [];
  await page.route("**/api/nearby?**", async route => {
    const query = new URL(route.request().url()).searchParams;
    queries.push(query);
    await route.fulfill({ json: { items: query.get("offset") === "0" ? [cafe] : [], next_offset: query.get("offset") === "0" ? 8 : null } });
  });
  await page.goto("/#nearby");
  const row = page.getByRole("button", { name: /Fictional demo café/ });
  const pin = page.getByRole("button", { name: "Select " + cafe.name });
  await pin.focus();
  await page.keyboard.press("Enter");
  await expect(row).toHaveAttribute("aria-pressed", "true");
  await row.click();
  await expect(pin).toHaveAttribute("aria-pressed", "true");
  await pin.focus();
  await page.keyboard.press("Enter");
  await expect(row).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".map-credit")).toBeVisible();
  await expect(page.getByText(/Street map unavailable/)).toBeVisible();
  await page.getByRole("button", { name: "Show full list" }).click();
  await expect(pin).toHaveCount(0);
  await expect(row).toBeVisible();
  await page.getByRole("button", { name: "Next cafés" }).click();
  await expect(page.getByText(/No cafés in this area/)).toBeVisible();
  expect(queries.at(-1)?.get("offset")).toBe("8");
  await page.getByLabel("Search origin").selectOption("Downtown");
  await expect(row).toBeVisible();
  expect(Object.fromEntries(queries.at(-1)!)).toMatchObject({ lat: "30.048400", lng: "31.238500", radius: "3000", offset: "0" });
});

test("location permission, manual fallback, rate limits and outage recovery", async ({ page, context }) => {
  const statuses = [429, 503, 200];
  await page.route("**/api/nearby?**", route => route.fulfill({ status: statuses.shift() ?? 200,
    headers: { "retry-after": "5" }, json: { items: [], next_offset: null } }));
  await page.addInitScript(() => Object.defineProperty(navigator.geolocation, "getCurrentPosition", {
    configurable: true, value: (_: unknown, fail: (e: { code: number }) => void) => fail({ code: 1 }),
  }));
  await page.goto("/#nearby");
  await expect(page.getByText(/Too many nearby searches.*5 seconds/)).toBeVisible();
  await page.getByText("Retry search").click();
  await expect(page.getByText(/Nearby search is temporarily unavailable/)).toBeVisible();
  await page.getByText("Retry search").click();
  await expect(page.getByText(/No cafés in this area/)).toBeVisible();
  await page.getByText("Use my location").click();
  await expect(page.getByText(/permission denied/i)).toBeVisible();
  await page.evaluate(() => Reflect.deleteProperty(navigator.geolocation, "getCurrentPosition"));
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 30.1, longitude: 31.2 });
  const located = page.waitForRequest(r => r.url().includes("/api/nearby?lat=30.100000&lng=31.200000"));
  await page.getByText("Use my location").click();
  await located;
  await expect(page.getByLabel("Search origin")).toHaveValue("Your location");
});
