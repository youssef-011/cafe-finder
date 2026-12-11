import { expect, test } from "@playwright/test";
test("registration validates password, supports keyboard visibility and handles duplicate email",async ({page})=>{
  await page.setViewportSize({ width:360,height:800 });
  await page.goto("/register");
  await page.getByLabel("Email address").fill("reader@example.com");
  const password=page.getByLabel("Password",{exact:true});
  await password.fill("short");
  await password.press("Tab");
  await expect(page.getByRole("button",{name:"Show password"})).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(password).toHaveAttribute("type","text");
  const submit=page.getByRole("button",{name:"Create account"});
  await submit.click();
  await expect(page.getByText("Use 15 to 128 characters for your password.")).toBeVisible();
  await expect(password).toBeFocused();
  await expect(password).toHaveAttribute("aria-invalid","true");
  await expect(password).toHaveAccessibleDescription("Use 15 to 128 characters for your password.");
  await password.fill("long enough for the test");
  await expect(password).toHaveAccessibleDescription("Use 15 to 128 characters.");
  await page.route("**/api/auth/register",r=>r.fulfill({status:409,json:{}}));
  await submit.click();
  await expect(page.getByText(/already exists/)).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(360);
});
test("favorites requires a session and sign-in handles rejected credentials, quota and outage",async ({page})=>{
  await page.goto("/favorites");
  await expect(page).toHaveURL(/signin\?returnTo=%2Ffavorites/);
  const codes=[401,429,503];
  await page.route("**/api/auth/login",r=>r.fulfill({status:codes.shift(),headers:{"retry-after":"7"},json:{}}));
  await page.getByLabel("Email address").fill("person@example.com");
  await page.getByLabel("Password",{exact:true}).fill("test");
  for(const message of [/incorrect/,/7 seconds/,/temporarily unavailable/]){
    await page.getByRole("button",{name:"Sign in",exact:true}).click();
    await expect(page.getByRole("status")).toContainText(message);
  }
});
