import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { analyseExample, openItem } from "./helpers";

// Automated WCAG 2.1 AA scan (axe-core) of every screen. Automated checks catch only part of
// the problems; keyboard and screen-reader behaviour is also reviewed by hand (docs/decisions.md).
async function scan(page: Page, screen: string) {
  // Entrance animations fade content in, sliding pills move under their labels and colours
  // transition: measure contrast only once everything has settled. Some elements rest
  // transformed or see-through on purpose (an open chevron, the landing page's decorative
  // squares), so "settled" means no inline transform or opacity changed over the last polls
  // and no finite animation is still running.
  await page.waitForFunction(
    () => {
      const w = window as unknown as { __lastStyles?: string; __stillFor?: number };
      const styles = [
        ...document.querySelectorAll<HTMLElement>("[style*=transform], [style*=opacity]"),
      ]
        .map((el) => `${el.style.transform};${el.style.opacity}`)
        .join("|");
      w.__stillFor = w.__lastStyles === styles ? (w.__stillFor ?? 0) + 1 : 0;
      w.__lastStyles = styles;
      return (
        w.__stillFor >= 2 &&
        document
          .getAnimations()
          .every(
            (a) =>
              a.playState !== "running" || a.effect?.getComputedTiming().iterations === Infinity,
          )
      );
    },
    undefined,
    { timeout: 5000, polling: 100 },
  );
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const found = results.violations.map(
    (v) =>
      `${screen}: [${v.impact ?? "?"}] ${v.id}: ${v.help}\n` +
      v.nodes
        .slice(0, 3)
        .map((n) => `    ${n.target.join(" ")} ${n.failureSummary ?? ""} ${n.html.slice(0, 160)}`)
        .join("\n"),
  );
  expect(found, found.join("\n")).toEqual([]);
}

test("every screen passes an automated WCAG 2.1 AA scan", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: /Analyse request/ })).toBeVisible();
  // The feedback section shows once the server names a form (a placeholder in this run).
  await expect(page.getByRole("link", { name: /Give feedback/ })).toHaveAttribute(
    "href",
    "https://forms.gle/e2e-placeholder",
  );
  await scan(page, "input");

  await analyseExample(page);
  await scan(page, "guided question");
  await page.getByRole("button", { name: /Compare answers/ }).click();
  await expect(page.getByRole("button", { name: /^Choose “/ }).first()).toBeVisible();
  await page.waitForTimeout(400); // let the cards finish animating before measuring contrast
  await scan(page, "compare answers");
  await page.getByRole("button", { name: "All questions" }).click();
  await scan(page, "all questions");

  const item = await openItem(page, "place orders online");
  await item.getByRole("button", { name: /More actions for/ }).click();
  await page.getByRole("button", { name: /^Possible meanings/ }).click();
  await page.getByRole("button", { name: "Show possible meanings" }).click();
  await expect(page.getByRole("region", { name: /Possible meanings of/ })).toBeVisible();
  await item.getByRole("button", { name: /More actions for/ }).click();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await scan(page, "requirement selected (meanings + edit open)");

  await page.getByRole("tab", { name: /Scenarios/ }).click();
  await expect(page.getByRole("article").first()).toBeVisible();
  await scan(page, "scenarios");

  await page.getByRole("tab", { name: /Build rules/ }).click();
  await scan(page, "build rules");
  await page.getByRole("tab", { name: /History/ }).click();
  await scan(page, "history");

  await page.getByRole("button", { name: /^Build brief/ }).click();
  await expect(page.getByRole("heading", { name: "Your project brief" })).toBeVisible();
  await expect(page.getByLabel("Brief (Markdown, editable)")).toBeVisible();
  await scan(page, "brief (edit)");
  await page.getByRole("tab", { name: "Preview" }).click();
  await scan(page, "brief (preview)");

  await page.getByRole("button", { name: "Help", exact: true }).click();
  await page.waitForTimeout(300);
  await scan(page, "help");
});
