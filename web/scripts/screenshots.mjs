// iPhone-size screenshots of every screen, light and dark, into web/screenshots/.
// Usage: node scripts/screenshots.mjs [baseUrl]   (signs in with OWNER_EMAIL / OWNER_PASSWORD from ../.env)
import { readFileSync, mkdirSync } from "node:fs";
import { chromium, devices } from "@playwright/test";

const env = Object.fromEntries(
  readFileSync(new URL("../../.env", import.meta.url), "utf8")
    .split("\n")
    .filter((l) => l.includes("=") && !l.startsWith("#"))
    .map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1).trim()]),
);
const base = process.argv[2] ?? "http://localhost:5173";
const outDir = new URL("../screenshots/", import.meta.url);
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({ channel: "chrome" });
for (const scheme of ["light", "dark"]) {
  const ctx = await browser.newContext({ ...devices["iPhone 15 Pro"], colorScheme: scheme });
  const page = await ctx.newPage();
  const shot = async (name, opts = {}) => {
    await page.waitForTimeout(700);
    await page.screenshot({ path: new URL(`${scheme}-${name}.png`, outDir).pathname, ...opts });
    console.log("shot", scheme, name);
  };
  await page.goto(base);
  await page.waitForSelector("#email");
  await shot("01-sign-in");
  await page.fill("#email", env.OWNER_EMAIL);
  await page.fill("#password", env.OWNER_PASSWORD);
  await page.click("button[type=submit]");
  await page.waitForSelector(".tabbar");
  await page.waitForSelector(".deal, .empty", { timeout: 15000 });
  await page.evaluate(() => document.fonts.ready);
  await shot("02-deals");
  const first = page.locator(".deal").first();
  if (await first.count()) {
    await first.click();
    await page.waitForSelector(".sheet");
    await page.waitForTimeout(600);
    await shot("03-deal-detail");
    await page.locator(".sheet-body").evaluate((el) => el.scrollTo(0, el.scrollHeight));
    await shot("04-deal-detail-actions");
    await page.click("[aria-label=Close]");
    // swipe preview: drag a row halfway so the Save layer shows
    const box = await page.locator(".deal").nth(1).boundingBox();
    if (box) {
      await page.mouse.move(box.x + 40, box.y + box.height / 2);
      await page.mouse.down();
      await page.mouse.move(box.x + 90, box.y + box.height / 2, { steps: 4 });
      await page.mouse.move(box.x + 150, box.y + box.height / 2, { steps: 4 });
      await shot("05-swipe-to-save");
      await page.mouse.move(box.x + 60, box.y + box.height / 2, { steps: 4 });
      await page.mouse.up();
    }
  }
  await page.click("nav >> text=Searches");
  await shot("06-searches");
  await page.locator(".group-row .grow").first().click();
  await page.waitForSelector(".sheet");
  await shot("07-edit-search");
  await page.click("[aria-label=Close]");
  await page.click("nav >> text=Saved");
  await page.waitForSelector(".deal, .empty");
  await shot("08-saved");
  // Bought: buy the top deal, log a sale, shoot the ledger, then undo it all through the UI.
  await page.click("nav >> text=Deals");
  await page.waitForSelector(".deal");
  await page.locator(".deal").first().click();
  await page.waitForSelector(".sheet");
  await page.locator(".sheet .actions-row button", { hasText: "Bought" }).click();
  await page.click("text=Mark bought");
  await page.waitForTimeout(1000);
  await page.click("nav >> text=Saved");
  await page.click(".segmented >> text=Bought");
  await page.waitForSelector(".scoreboard");
  await page.locator(".deal").first().click();
  await page.waitForSelector(".flip", { timeout: 8000 }).catch(async (e) => {
    await page.screenshot({ path: "/private/tmp/claude-501/s/066814349522/scratchpad/fail.png" });
    throw e;
  });
  await page.fill(".flip input[aria-label='Sold for']", "70");
  await page.click("text=Mark sold");
  await page.waitForTimeout(1200);
  await shot("09b-flip");
  await page.click("[aria-label=Close]");
  await page.waitForTimeout(2600); // let the toast clear
  await shot("09-bought");
  await page.locator(".deal").first().click();
  await page.waitForSelector(".flip");
  await page.locator(".sheet-body").evaluate((el) => el.scrollTo(0, el.scrollHeight));
  await page.click("text=Remove from Bought");
  await page.waitForTimeout(1000);
  await page.click("nav >> text=Settings");
  await page.waitForSelector(".group");
  const mask = [page.locator(".sub", { hasText: "@" })];
  const maskColor = scheme === "dark" ? "#2C3446" : "#C9CDC4";
  await shot("10-settings", { mask, maskColor });
  await page.locator(".screen").evaluate((el) => el.scrollTo(0, el.scrollHeight));
  await shot("11-settings-bottom", { mask, maskColor });
  await ctx.close();
}
await browser.close();
