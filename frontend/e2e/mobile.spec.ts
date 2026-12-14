import { devices, expect, test } from "@playwright/test";

import { analyseExample } from "./helpers";

// Phones: nothing scrolls sideways, the header stays one short row, the headline fits, and the
// whole flow can be finished on a small screen.
test.use({ ...devices["iPhone 13"], defaultBrowserType: "chromium" });

const overflow = (page: import("@playwright/test").Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

test("phone: no sideways scroll, a one-row header, and the flow works", async ({ page }) => {
  await page.goto("/");
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  const header = page.locator("header").first();
  expect((await header.boundingBox())?.height ?? 999).toBeLessThan(90);
  const headline = page.getByRole("heading", { level: 1 });
  const box = await headline.boundingBox();
  const width = page.viewportSize()?.width ?? 0;
  for (const word of await headline.locator("span[aria-hidden] > span").all()) {
    const b = await word.boundingBox();
    expect(b && b.x >= 0 && b.x + b.width <= width + 1).toBe(true);
  }
  expect(box).not.toBeNull();

  // The label tiles sit in a swipeable row on the water, not stacked off the waves.
  const tiles = page.locator("#labels li");
  await expect(tiles).toHaveCount(3);
  const [a, b] = [await tiles.nth(0).boundingBox(), await tiles.nth(1).boundingBox()];
  expect(Math.abs((a?.y ?? 0) - (b?.y ?? 99))).toBeLessThan(40);

  await analyseExample(page);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expect((await header.boundingBox())?.height ?? 999).toBeLessThan(90);
  await page.getByRole("button", { name: /^Build brief/ }).click();
  await expect(page.getByRole("heading", { name: "Your project brief" })).toBeVisible();
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  await page.getByRole("button", { name: "Back to review" }).click();
  await expect(page.getByRole("heading", { name: "Here’s what we found" })).toBeVisible();
});
