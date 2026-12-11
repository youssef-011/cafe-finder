import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { mkdir } from "node:fs/promises";

const gallery = join(tmpdir(),"Cafe-Finder-T25-Visual-Review");
async function capture(page: Page, state: string) {
  await mkdir(gallery,{ recursive:true });
  for (const width of [1440,390]) {
    await page.setViewportSize({ width, height:width === 390 ? 844 : 1000 });
    await page.evaluate(() => document.fonts.ready);
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await page.screenshot({ path:join(gallery,state+"-"+width+".png"), fullPage:true, animations:"disabled" });
  }
}

test("catalogue filters persist in the URL and restore across paging and history", async ({ page }) => {
  await page.goto("/search");
  await capture(page,"18-catalogue");
  await page.getByLabel("Café name begins with").fill("Demo");
  await page.getByRole("textbox",{name:"Exact tag"}).fill("wifi");
  await page.getByLabel("Minimum catalogue rating").fill("4");
  await page.getByLabel("Price level").selectOption("2");
  await page.getByRole("combobox",{name:"Sort by"}).selectOption("rating");
  await page.getByRole("button",{name:"Search cafés"}).press("Enter");
  await expect(page.getByRole("listitem").first()).toContainText("Fictional demo café");
  await page.reload();
  await expect(page.getByRole("textbox",{name:"Exact tag"})).toHaveValue("wifi");
  await expect(page.getByRole("listitem").first()).toContainText("Catalogue rating");
  await capture(page,"19-active-filters");
  await page.getByRole("button",{name:"Clear search"}).click();
  await expect(page).toHaveURL(/\/search$/);
  await page.getByRole("textbox",{name:"Exact tag"}).fill("openstreetmap");
  await page.getByRole("combobox",{name:"Sort by"}).selectOption("rating");
  await page.getByRole("button",{name:"Search cafés"}).click();
  await page.getByRole("link",{name:"Next page"}).click();
  await expect(page.getByRole("status")).toHaveText("Showing 9–16");
  await expect(page.getByRole("listitem").first()).toContainText("Not listed");
  await capture(page,"20-sorted-page-two");
  await page.goBack();
  await expect(page.getByRole("status")).toHaveText("Showing 1–8");
  await page.getByRole("textbox",{name:"Exact tag"}).fill("nonexistent-catalogue-tag");
  await page.getByRole("button",{name:"Search cafés"}).click();
  await expect(page.getByRole("status")).toContainText("No cafés match");
  await capture(page,"21-empty-search");
});

test("another browser session discovers, edits and deletes its own review", async ({ page, browser, baseURL }) => {
  const email = randomUUID()+"@example.com", password = randomUUID();
  async function credentials(p: Page) {
    await p.getByLabel("Email address").fill(email);
    await p.getByLabel("Password",{exact:true}).fill(password);
  }
  await page.goto("/register"); await credentials(page);
  await page.getByRole("button",{name:"Create account"}).click();
  await expect(page.getByText("Account created. Sign in to continue.")).toBeVisible();
  await credentials(page); await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await expect(page.getByText(/haven’t saved/)).toBeVisible();
  const detail = "/cafes/ce5ba269-e4dd-5ba2-9dfc-b30857169863";
  await page.goto(detail);
  await page.getByRole("button",{name:"Write a review"}).click();
  await page.getByRole("radio",{name:"4 out of 5"}).press("Space");
  await page.getByLabel("Comment (optional)").fill("Fictional demo review · A quiet table for reading.");
  await page.getByRole("button",{name:"Publish review"}).click();
  await expect(page.locator(".review-summary")).toContainText("3 community reviews");
  const device = await browser.newContext({baseURL});
  try {
    const second = await device.newPage(); await second.goto("/signin"); await credentials(second);
    await second.getByRole("button",{name:"Sign in",exact:true}).click();
    await expect(second.getByText(/haven’t saved/)).toBeVisible();
    await second.goto(detail); await second.getByRole("button",{name:"Edit your review"}).click();
    await expect(second.getByRole("radio",{name:"4 out of 5"})).toBeChecked();
    await second.getByRole("radio",{name:"3 out of 5"}).press("Space");
    await capture(second,"22-edit-review");
    await second.getByRole("button",{name:"Save changes"}).click();
    await expect(second.locator(".review-summary")).toHaveText("4 / 5 from 3 community reviews");
    await capture(second,"23-updated-rating");
    await second.getByRole("button",{name:"Delete your review"}).click();
    await expect(second.getByRole("button",{name:"Keep review"})).toBeFocused();
    await capture(second,"24-confirm-deletion");
    await second.getByRole("button",{name:"Confirm deletion"}).click();
    await expect(second.locator(".review-summary")).toHaveText("4.5 / 5 from 2 community reviews");
    await expect(second.getByRole("button",{name:"Write a review"})).toBeEnabled();
    await capture(second,"25-after-deletion");
  } finally { await device.close(); }
});
