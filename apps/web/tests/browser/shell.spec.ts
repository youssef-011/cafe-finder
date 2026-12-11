import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", route => route.abort());
});

test("the shell reflows from phone to desktop with a loaded editorial image", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("main").getByRole("heading", { level: 1 })).toHaveText("Find your kind of café.");
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  const image = page.getByRole("img", { name: /sunlight/i });
  await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.naturalWidth > 0)).toBe(true);
  for (const width of [360, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    const action = await page.getByRole("link", { name: "Explore cafes" }).boundingBox();
    const figure = await image.boundingBox();
    expect(action).not.toBeNull();
    expect(figure).not.toBeNull();
    if (!action || !figure) throw new Error("The hero elements must be rendered");
    expect(action.height).toBeGreaterThanOrEqual(44);
    if (width < 1024) expect(action.y + action.height).toBeLessThanOrEqual(figure.y);
    else expect(action.x + action.width).toBeLessThan(figure.x);
  }
});

test("keyboard access, focus, contrast, and reduced motion use the implemented styles", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await expect(skip).toHaveCSS("outline-width", "2px");
  await expect(skip).toHaveCSS("outline-color", "rgb(36, 79, 160)");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  const action = page.getByRole("link", { name: "Explore cafes" });
  await expect(action).toHaveCSS("transition-duration", "0s, 0s");
  const ratio = await action.evaluate((node) => {
    const style = getComputedStyle(node);
    const luminance = (rgb: string) => {
      const linear = (rgb.match(/\d+/gu) ?? []).slice(0, 3).map((value) => {
        const channel = Number(value) / 255;
        return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
      });
      return linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
    };
    const values = [luminance(style.color), luminance(style.backgroundColor)];
    return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
  });
  expect(ratio).toBeGreaterThan(7.49);
});

test("the built route uses three local fonts and shapes Arabic in mixed text", async ({ page }) => {
  const fontResponses = new Map<string, number>();
  page.on("response", (response) => {
    if (response.request().resourceType() === "font") fontResponses.set(response.url(), response.status());
  });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await expect.poll(() => fontResponses.size).toBe(3);
  for (const [url, status] of fontResponses) {
    expect(new URL(url).origin).toBe(new URL(page.url()).origin);
    expect(status).toBe(200);
  }

  const cdp = await page.context().newCDPSession(page);
  await cdp.send("DOM.enable");
  await cdp.send("CSS.enable");
  const { root } = await cdp.send("DOM.getDocument");
  for (const [selector, pattern] of [["h1", /Fraunces/i], [".hero-copy p", /Manrope/i], ["bdi[lang=ar]", /Noto Sans Arabic/i]] as const) {
    const { nodeId } = await cdp.send("DOM.querySelector", { nodeId: root.nodeId, selector });
    const { fonts } = await cdp.send("CSS.getPlatformFontsForNode", { nodeId });
    expect(fonts.some((font) => font.isCustomFont && pattern.test(font.familyName) && font.glyphCount > 0)).toBe(true);
  }

  const bdi = page.locator("bdi[lang=ar]");
  await bdi.evaluate((node) => { node.textContent = "مَقْهَى النيل – Nile Cafe"; });
  await expect(bdi).toHaveCSS("direction", "rtl");
  expect(await bdi.evaluate((node) => {
    const ctx = document.createElement("canvas").getContext("2d");
    if (!ctx) return false;
    ctx.font = `500 30px ${getComputedStyle(node).fontFamily}`;
    return Math.abs(ctx.measureText("مقهى").width - ctx.measureText("م\u200cق\u200cه\u200cى").width) > 1;
  })).toBe(true);
  await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});

test("the status control presents rate limiting, unavailability, and recovery", async ({ page }) => {
  const statuses = [429, 503, 200];
  await page.route("**/api/health", async (route) => {
    const status = statuses.shift() ?? 500;
    await route.fulfill({ status, headers: status === 429 ? { "retry-after": "7" } : {}, json: { status: "ok" } });
  });
  await page.goto("/status");
  const check = page.getByRole("button", { name: "Check API status" });
  const notice = page.locator(".service").getByRole("status");
  await expect(notice).toContainText("Check whether");
  await check.click();
  await expect(notice).toContainText("Try again in 7 seconds");
  await check.click();
  await expect(notice).toContainText("temporarily unavailable");
  await check.click();
  await expect(notice).toHaveText("The API is responding.");

  expect((await page.request.get("/api/auth")).status()).toBe(404);
  const profile = await page.request.get("/api/me");
  expect(profile.status()).toBe(401);
  expect(profile.headers()["www-authenticate"]).toBe("Bearer");
  expect((await page.request.get("/api/health")).status()).toBe(503);
});
