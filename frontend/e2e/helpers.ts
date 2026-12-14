import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect } from "@playwright/test";
import type { Page } from "@playwright/test";

/** The bakery request the backend tests and these flows are written against. Its saved
 *  responses live in tests/mock_data/llm_responses/sample_bakery_*.json. */
export const BAKERY_REQUEST = readFileSync(
  fileURLToPath(new URL("../../tests/mock_data/requests/sample_bakery.txt", import.meta.url)),
  "utf-8",
);

/** Paste the bakery request and analyse it (saved responses backend). The "Try the example"
 *  button (the tech fest request) has its own test. */
export async function analyseExample(page: Page) {
  await page.goto("/");
  await page.getByRole("textbox").first().fill(BAKERY_REQUEST);
  await page.getByRole("button", { name: /Analyse request/ }).click();
  await expect(page.getByRole("heading", { name: "Here’s what we found" })).toBeVisible();
}

/** Select one requirement in the Requirements list; returns its row with the actions open. */
export async function openItem(page: Page, text: string) {
  const row = page
    .getByRole("button", { name: /^Select REQ-/ })
    .filter({ hasText: text })
    .first();
  if ((await row.getAttribute("aria-expanded")) !== "true") await row.click();
  return page.getByRole("listitem").filter({ has: row }).first();
}
