import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

import { analyseExample, openItem } from "./helpers";

// The main flow: paste -> answer (grouped questions, suggestions) -> approve -> submit -> copy.
test("paste, answer, approve, undo, submit and copy the brief", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/");
  await analyseExample(page);
  await expect(page.getByText(/responses recorded earlier/)).toBeVisible(); // rule 10 label
  await page.screenshot({ path: "test-results/screens/1-workspace.png", fullPage: true });

  // Guided flow: one question at a time, the most important Missing one first.
  const card = page.locator("main").getByRole("form").first();
  await expect(page.getByText(/^Step 1 of \d+$/)).toBeVisible();
  await expect(card).toContainText("How should people pay");
  await expect(page.getByText("★ Most important")).toBeVisible();
  await expect(card).toContainText("Why this matters");
  await expect(card).toContainText("Suggested for beginners");

  // Compare answers before choosing: "In person" makes the payment-methods question unnecessary.
  // Nothing is saved by the preview.
  await page.getByRole("button", { name: /Compare answers/ }).click();
  const inPerson = page
    .getByRole("listitem")
    .filter({ has: page.getByRole("heading", { name: "In person", exact: true }) });
  await expect(inPerson).toContainText(/no longer needed/);
  await expect(page.getByText(/0 of \d+ answered/)).toBeVisible();
  await page.screenshot({ path: "test-results/screens/2-compare.png", fullPage: true });
  await inPerson.getByRole("button", { name: "Choose “In person”" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Answer saved" })).toBeVisible();
  await expect(page.getByText(/^1 of \d+ answered/)).toBeVisible();

  // The next question slides in. Missing and Unclear take turns, so step 2 is about the
  // client's own vague words. A vague typed answer gets an easier follow-up instead of being
  // accepted.
  const form = page.locator("main").getByRole("form");
  await expect(page.getByText(/^Step 2 of \d+$/)).toBeVisible();
  await expect(form).not.toContainText("How should people pay"); // the old card has left
  const second = form.first();
  const custom = second.getByRole("radio", { name: /Something else/ });
  if (await custom.count()) await custom.check();
  await second.getByPlaceholder("Type your answer").fill("not sure, maybe later");
  await second.getByRole("button", { name: "Save answer" }).click();
  await expect(page.getByText(/Let’s pin that down/)).toBeVisible();
  await expect(page.getByText(/Easier question 1 of 3/)).toBeVisible();
  await page.screenshot({ path: "test-results/screens/3-follow-up.png", fullPage: true });

  // "Previous" goes back to change the last answer.
  await page.getByRole("button", { name: "← Previous" }).click();
  await expect(page.getByText("Changing an earlier answer")).toBeVisible();
  await page.getByRole("button", { name: "Back to where I was →" }).click();
  await expect(page.getByText(/Let’s pin that down/)).toBeVisible();

  // The list view shows every question. "Use this" takes a suggestion in one click; the
  // payment-methods question is gone after "In person".
  await page.getByRole("button", { name: "All questions" }).click();
  await page
    .getByRole("button", { name: /^Use this suggestion:/ })
    .first()
    .click();
  const yours = page.getByRole("region", { name: /Your answers \(3\)/ });
  await expect(yours).toContainText("How should people pay");
  await expect(page.getByText(/Which payment methods/)).toBeHidden();
  await page.getByRole("button", { name: "One at a time" }).click();

  // Approve a confirmed item: select it in the Requirements list.
  const menu = await openItem(page, "menu page");
  await menu.getByRole("button", { name: "Approve" }).click();
  await expect(menu).toContainText("Approved");

  // A fabricated quote is refused with the server's reason, and nothing changes.
  await menu.getByRole("button", { name: /More actions for/ }).click();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("Quote from the request").fill("free delivery for everyone");
  await page.getByRole("button", { name: "Save edit" }).click();
  await expect(page.getByText(/not in the original request/)).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();

  // Undo the approval from History.
  await page.getByRole("tab", { name: /History/ }).click();
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect(page.getByText(/Undid DEC-/)).toBeVisible();

  // Build brief: the brief screen shows the client's answer, keeps open points "To be confirmed"
  // with the suggestion labelled, and can be copied.
  await page.getByRole("button", { name: /^Build brief/ }).click();
  await expect(page.getByRole("heading", { name: "Your project brief" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /Must implement/ })).toBeVisible();
  await page.screenshot({ path: "test-results/screens/3-brief.png", fullPage: true });
  const brief = page.getByLabel("Brief (Markdown, editable)");
  await expect(brief).toHaveValue(/Client answer/);
  await expect(brief).toHaveValue(/To be confirmed/);
  await expect(brief).toHaveValue(/Suggested for beginners: .+ \(AI suggestion, not agreed\)/);
  await page.getByRole("button", { name: "Copy brief" }).click();
  await expect(page.getByRole("button", { name: "✓ Copied" })).toBeVisible();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toContain("# Project brief (draft)");
  // Download PDF saves a real PDF file straight away (no print dialog).
  let printed = false;
  await page.exposeFunction("markPrinted", () => (printed = true));
  await page.evaluate(() => {
    window.print = () => void (window as unknown as { markPrinted: () => void }).markPrinted();
  });
  const [pdf] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  expect(pdf.suggestedFilename()).toBe("project-brief.pdf");
  const bytes = readFileSync((await pdf.path()) ?? "");
  expect(bytes.subarray(0, 8).toString()).toBe("%PDF-1.4");
  expect(bytes.toString()).toContain("(Project brief \\(draft\\))");
  expect(printed).toBe(false);
  await page.getByRole("button", { name: "Back to review" }).click();
  await expect(page.getByRole("heading", { name: "Here’s what we found" })).toBeVisible();
});

test("Try the example loads the tech fest request, answered from saved responses", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: /Try the example/ }).click();
  await expect(page.getByRole("textbox").first()).toHaveValue(/college technical fest/);
  await page.getByRole("button", { name: /Analyse request/ }).click();
  await expect(page.getByRole("heading", { name: "Here’s what we found" })).toBeVisible();
  await expect(page.getByText(/responses recorded earlier/)).toBeVisible(); // rule 10 label
  await expect(page.getByTestId("original-text")).toContainText("leaderboard");
  await expect(page.getByText(/^Step 1 of \d+$/)).toBeVisible();
  // Missing and Unclear take turns: after the top Missing question comes the top Unclear one,
  // about the client's own words "Some events might be paid".
  await page
    .getByRole("button", { name: /Not sure yet/ })
    .first()
    .click();
  await expect(page.locator("main").getByRole("form").first()).toContainText(
    "Will any events require payment?",
  );
});

test("keyboard: tabs move with arrow keys", async ({ page }) => {
  await analyseExample(page);
  await page.getByRole("tab", { name: /Scenarios/ }).focus();
  await page.keyboard.press("ArrowRight");
  const next = page.getByRole("tab", { name: /Build rules/ });
  await expect(next).toBeFocused();
  await expect(next).toHaveAttribute("aria-selected", "true");
});

test("help opens from the header and explains every main button", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Help", exact: true }).click();
  const help = page.locator("details#help");
  await expect(help).toHaveAttribute("open", "");
  for (const name of ["Use this", "Not sure yet", "Build brief", "Download PDF"]) {
    await expect(help).toContainText(name);
  }
});

// Improvements: Parallel Reality and scenarios, on saved responses.
test("readings and scenarios become client decisions in the brief", async ({ page }) => {
  await analyseExample(page);

  // Parallel Reality on "place orders online": readings are AI suggestions until chosen.
  const item = await openItem(page, "place orders online");
  await item.getByRole("button", { name: /More actions for/ }).click();
  await page.getByRole("button", { name: /^Possible meanings/ }).click();
  await page.getByRole("button", { name: "Show possible meanings" }).click();
  const readings = page.getByRole("region", { name: /Possible meanings of/ });
  await expect(readings.getByText("AI suggestion")).toBeVisible();
  await page.screenshot({ path: "test-results/screens/4-readings.png", fullPage: true });
  await readings.getByRole("button", { name: "The client means this" }).first().click();
  await expect(readings.getByText("✓ Chosen")).toBeVisible();
  await expect(item).toContainText("Approved");

  // Scenario: two customers order the last cake. The cards are prepared automatically; the
  // choice is stored as a business rule.
  await page.getByRole("tab", { name: /Scenarios/ }).click();
  const card = page.getByRole("article").filter({ hasText: "the last item" }).last();
  await expect(card).toContainText("cake");
  await card.getByRole("radio").first().check();
  await card.getByRole("button", { name: "Record the client’s choice" }).click();
  await expect(card).toContainText("Client chose:");
  const rule = (await card.getByText(/^Business rule:/).textContent())?.replace(
    "Business rule: ",
    "",
  );
  await page.screenshot({ path: "test-results/screens/5-scenarios.png", fullPage: true });

  await page.getByRole("button", { name: /^Build brief/ }).click();
  const brief = page.getByLabel("Brief (Markdown, editable)");
  await expect(brief).toHaveValue(/Business rules chosen by the client/);
  expect(rule).toBeTruthy();
  expect(await brief.inputValue()).toContain(rule ?? "missing rule");
  await expect(brief).toHaveValue(/Meanings confirmed for unclear wording/);
});
