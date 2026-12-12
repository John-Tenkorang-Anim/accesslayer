import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";

/** Generate the same two-column test paper the API tests use. */
function makeFixturePdf(): string {
  const dir = path.resolve("test-results/fixtures");
  mkdirSync(dir, { recursive: true });
  const file = path.join(dir, "two-column-paper.pdf");
  execFileSync(
    path.resolve("../../services/api/.venv/bin/python"),
    [
      "-c",
      "import sys; sys.path.insert(0, 'tests'); from pdf_factory import two_column_paper; " +
        `open(${JSON.stringify(file)}, 'wb').write(two_column_paper())`,
    ],
    { cwd: path.resolve("../../services/api") },
  );
  return file;
}

async function expectNoAxeViolations(page: Page) {
  // From the top: a control scrolled under the sticky top bar counts as too
  // small (target-size), so the result would depend on where the last step
  // left the page. Instant, because the page scrolls smoothly: axe would
  // otherwise run mid-scroll, with the breadcrumb still under the bar.
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  const summary = results.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`,
  );
  expect(summary, summary.join("\n")).toEqual([]);
}

const PASSWORD = "a long enough password";
let accounts = 0;

/** A new email for each account the tests make. */
function newEmail(): string {
  accounts += 1;
  return `reader-${Date.now()}-${accounts}@example.org`;
}

/** Every test starts signed in to an account of its own. */
test.beforeEach(async ({ page }) => {
  const r = await page.request.post("/api/auth/signup", {
    data: { email: newEmail(), password: PASSWORD },
  });
  expect(r.status()).toBe(201);
});

/**
 * After an upload: open the document. A fast job can finish before the
 * "Open the document" link is clicked, and the page then goes to the
 * document by itself; either way ends on the reader.
 */
async function openWhenReady(page: Page) {
  const link = page.getByRole("link", { name: "Open the document" });
  const reader = page.getByRole("article");
  await link.or(reader).first().waitFor({ timeout: 45_000 });
  if (!(await reader.isVisible())) await link.click();
}

async function uploadAndOpen(page: Page): Promise<string> {
  await page.goto("/workspace");
  await page.getByLabel("Choose a document").setInputFiles(makeFixturePdf());
  await page.getByRole("button", { name: "Open in AccessLayer" }).click();
  await openWhenReady(page);
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: "Accessible Reading of Scientific Papers",
      exact: true,
    }),
  ).toBeVisible();
  return page.url();
}

test("landing page and workspace are accessible and the skip link works", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { level: 1, name: "Read any document your way." }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to main content" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeVisible();

  await page.getByRole("link", { name: "Open workspace" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Overview" }))
    .toHaveAttribute("aria-current", "page");
  await expectNoAxeViolations(page);
});

test("choosing no file shows an error tied to the file field", async ({ page }) => {
  await page.goto("/workspace");
  await page.getByRole("button", { name: "Open in AccessLayer" }).click();
  const input = page.getByLabel("Choose a document");
  await expect(input).toBeFocused();
  await expect(input).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("Choose a file first.")).toBeVisible();
});

test("upload, read, navigate, give feedback and delete", async ({ page }) => {
  await uploadAndOpen(page);
  await expectNoAxeViolations(page);

  // Headings form a usable outline: one h1, sections as h2/h3.
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  for (const name of ["Abstract", "1 Introduction", "2 Method", "3 Conclusion", "References"]) {
    await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
  }
  await expect(page.getByRole("heading", { level: 3, name: "2.1 Tables" })).toBeVisible();

  // Contents links jump to sections.
  const contents = page.getByRole("navigation", { name: "Contents" });
  await contents.getByRole("link", { name: "3 Conclusion" }).click();
  await expect(page).toHaveURL(/#n\d+$/);

  // The table is a real table with header cells, values exactly as printed.
  const table = page.getByRole("table", { name: /Accuracy and latency/ });
  await expect(table.getByRole("columnheader")).toHaveText([/^Model/, /^Accuracy/, /^Latency/]);
  await expect(table.getByRole("rowheader")).toHaveText(["A", "B"]);
  await expect(table.getByRole("cell")).toHaveText(["91%", "12 ms", "94%", "30 ms"]);

  // Figure: caption is its accessible name; the figure itself is drawn from the PDF.
  const figure = page.getByRole("figure", { name: /Training loss falls/ });
  const image = figure.getByRole("img").first();
  await expect(image).toBeVisible();
  await expect
    .poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0);

  // Equation: typeset, with a spoken form for screen readers.
  const equation = page.getByRole("group", { name: "Equation 1" });
  await expect(equation.getByRole("math", { name: "T equals C plus a N plus b M" })).toBeAttached();

  // Feedback.
  await figure.getByRole("button", { name: "More for Figure 1" }).click();
  await figure.getByText("Report a problem").click();
  await figure.getByLabel("Partly").check();
  await figure.getByLabel("Information is missing").check();
  await figure.getByRole("button", { name: "Send feedback" }).click();
  await expect(figure.getByRole("status")).toHaveText("Thank you. Your feedback was saved.");

  // Delete.
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: /Delete “Accessible Reading/ }).click();
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByText("Nothing here yet.", { exact: false })).toBeVisible();
});

test("reading settings apply immediately, persist, and return focus", async ({ page }) => {
  await uploadAndOpen(page);
  const opener = page.getByRole("button", { name: "Settings", exact: true });
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Settings" });
  await expect(dialog).toBeVisible();
  await expectNoAxeViolations(page);

  // The list holds only the groups; a group's settings show once it is chosen.
  await expect(dialog.getByLabel("High contrast")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Text", exact: true }).click();
  await dialog.getByLabel("Largest").check();
  await dialog.getByRole("button", { name: "Color and motion" }).click();
  await dialog.getByLabel("High contrast").check();
  await dialog.getByRole("button", { name: "Figures, tables and math" }).click();
  await dialog.getByLabel("A list, one row at a time").check();
  await expect(page.locator("html")).toHaveAttribute("data-text-size", "200");

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();

  // Table now reads as a list of rows; the grid is hidden.
  await expect(page.getByRole("table", { name: /Accuracy and latency/ })).toBeHidden();
  await expect(page.getByText("Row 1:", { exact: false })).toBeAttached();

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "contrast");
  await expectNoAxeViolations(page); // high contrast at 200% text must still pass
});

test("contents sidebar can be hidden to give the text the whole window", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await uploadAndOpen(page);
  const contents = page.getByRole("navigation", { name: "Contents" });
  const text = page.locator("main#main");
  const before = (await text.boundingBox())!.width;

  await page.getByRole("button", { name: "Hide contents" }).click();
  await expect(contents).toBeHidden();
  const show = page.getByRole("button", { name: "Contents", exact: true });
  await expect(show).toBeFocused(); // focus is not lost
  expect((await text.boundingBox())!.width).toBeGreaterThan(before + 150);
  await page.screenshot({ path: "test-results/contents-hidden.png" });
  await expectNoAxeViolations(page);

  await page.reload(); // remembered, and applied before paint
  await expect(contents).toBeHidden();
  await show.click();
  await expect(contents).toBeVisible();
  await expect(page.getByRole("button", { name: "Hide contents" })).toBeFocused();
});

test("reader works with JavaScript disabled", async ({ browser, page }) => {
  const url = await uploadAndOpen(page);
  const context = await browser.newContext({
    javaScriptEnabled: false,
    storageState: await page.context().storageState(),
  });
  const noJs = await context.newPage();
  await noJs.goto(url);
  await expect(noJs.getByRole("heading", { level: 2, name: "1 Introduction" })).toBeVisible();
  await expect(noJs.getByRole("table", { name: /Accuracy and latency/ })).toBeVisible();
  await context.close();
});

test("highlight, note, remove a highlight, and write a note on a section", async ({ page }) => {
  await uploadAndOpen(page);

  // Highlight through the paragraph menu (works without a mouse selection).
  const menu = page.getByRole("button", { name: "Actions for this paragraph" }).first();
  await menu.click();
  await page.getByRole("button", { name: "Add a note" }).click();
  const note = page.getByRole("textbox", { name: "Note", exact: true });
  await expect(note).toBeFocused();
  await note.fill("Check this against Table 1.");
  await note.press("ControlOrMeta+Enter");
  await expect(page.locator("mark.hl").first()).toBeVisible();
  const panel = page.getByRole("complementary", { name: "Study panel" });
  await expect(panel.getByText("Check this against Table 1.")).toBeVisible();
  await expectNoAxeViolations(page);

  // Notes are saved with the document.
  await page.reload();
  await expect(page.locator("mark.hl").first()).toBeVisible();

  // A highlight can be taken away again: click it, then remove it.
  await page.locator("mark.hl").first().click();
  const popover = page.getByRole("dialog", { name: "Highlight" });
  await expect(popover).toBeVisible();
  await expectNoAxeViolations(page);
  await popover.getByRole("button", { name: "Remove highlight and note" }).click();
  await expect(page.locator("mark.hl")).toHaveCount(0);

  // A note about a section, with nothing highlighted.
  await page.getByRole("tab", { name: "Notes" }).click();
  await panel.getByRole("textbox", { name: "New note" }).fill("Reread the method before the exam.");
  await panel.getByRole("button", { name: "Save", exact: true }).click();
  await expect(panel.getByText("Reread the method before the exam.")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Delete note" })).toBeVisible();
  await expectNoAxeViolations(page);
});

test("practise with cards and calculate in the workspace", async ({ page }) => {
  await uploadAndOpen(page);
  const panel = page.getByRole("complementary", { name: "Study panel" });

  // Any paragraph can become a card; its text is the answer.
  await page.getByRole("button", { name: "Actions for this paragraph" }).nth(1).click();
  await page.getByRole("button", { name: "Make a practice card" }).click();
  const question = panel.getByRole("textbox", { name: "Question" });
  await expect(question).toBeFocused();
  await expect(panel.getByRole("textbox", { name: "Answer" })).not.toBeEmpty();
  await question.fill("What problem does the paper study?");
  await panel.getByRole("button", { name: "Add card" }).click();
  await expect(panel.getByText("to review")).toBeVisible();
  await expectNoAxeViolations(page);

  // Review: one question at a time, answer on request.
  await panel.getByRole("button", { name: "Review 1 card" }).click();
  await expect(panel.getByText("What problem does the paper study?")).toBeVisible();
  await panel.getByRole("button", { name: "Show answer" }).click();
  await expect(panel.getByRole("link", { name: "Find it in the text" })).toBeVisible();
  await expectNoAxeViolations(page);
  await panel.getByRole("button", { name: "Got it" }).click();
  await expect(panel.getByText("Done for now")).toBeVisible();
  await panel.getByRole("button", { name: "Back to practice" }).click();
  await expect(panel.getByText("All caught up.", { exact: false })).toBeVisible();

  // Calculator: lines are worked out as you type; the keypad types symbols.
  await panel.getByRole("radio", { name: "Calculator" }).check();
  const lines = panel.getByRole("textbox", { name: "Calculator lines" });
  await lines.fill("people = 120\npeople * 0.25\n");
  await lines.press("End");
  await panel.getByRole("button", { name: "previous answer" }).click();
  await panel.getByRole("button", { name: "times", exact: true }).click();
  await panel.getByRole("button", { name: "2", exact: true }).click();
  await expect(panel.getByRole("list", { name: "Results" })).toContainText("30");
  await expect(panel.getByRole("list", { name: "Results" })).toContainText("60");
  await expect(panel.locator(".calc-display-value")).toHaveText("60");
  await expectNoAxeViolations(page);
});

test("citations open their reference and can be hidden", async ({ page }) => {
  await uploadAndOpen(page);

  // The reference list is folded away; the count is there at a glance.
  const list = page.getByRole("region", { name: "Reference list" });
  await expect(list.getByText("2 sources")).toBeVisible();
  await expect(list.getByText("A paper about layout")).toBeHidden();

  // A citation opens its reference where you are reading.
  const cite = page.getByRole("button", { name: "Reference 1" });
  await cite.click();
  const dialog = page.getByRole("dialog", { name: "Reference 1" });
  await expect(dialog.getByText("A. Author. A paper about layout. 2020.")).toBeVisible();
  await expectNoAxeViolations(page);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(cite).toBeFocused();

  // ...and from there, its place in the list, which links back to the text.
  await cite.click();
  await dialog.getByRole("button", { name: "Show in the reference list" }).click();
  await expect(list.getByText("A paper about layout")).toBeVisible();
  await expect(page.locator("#ref-1")).toBeFocused();
  await expect(list.getByRole("link", { name: "Back to where it’s cited" })).toBeVisible();

  // Reading without citation marks.
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByRole("button", { name: "Source", exact: true }).click();
  await page
    .getByRole("group", { name: "Citation marks in the text" })
    .getByRole("radio", { name: "Hide" })
    .check();
  await page.getByRole("button", { name: "Close settings" }).click();
  await expect(page.getByRole("button", { name: "Reference 1" })).toBeHidden();
});

test("the owner can connect an AI model in Settings", async ({ page }) => {
  await page.goto("/settings?show=ai");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "AI model" })).toBeVisible();
  await expect(page.getByText("Not connected", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Anthropic API key")).toHaveAttribute("type", "password");
  await expect(page.getByRole("radio", { name: /Claude Opus 5\.5/ })).toBeChecked();
  await expectNoAxeViolations(page);

  // An empty key is not sent.
  await page.getByRole("button", { name: "Check and connect" }).click();
  await expect(page.getByLabel("Anthropic API key")).toBeFocused();
});

test("a figure explains itself in the AI tab and opens in the Visual Explorer", async ({ page }) => {
  await uploadAndOpen(page);
  const figure = page.getByRole("figure", { name: /Training loss falls/ });

  // The panel sits beside the text; "Describe figure" shows what is known about it.
  const describe = figure.getByRole("button", { name: "Describe figure" });
  await describe.click();
  await expect(describe).toHaveAttribute("aria-pressed", "true");
  const panel = page.getByRole("complementary", { name: "Study panel" });
  await expect(panel.getByRole("heading", { name: /Figure 1/ })).toBeVisible();
  // The rest of the text steps back while the panel is about this figure.
  await expect(page.locator(".reader")).toHaveAttribute("data-focus", "true");
  // Nothing is said about what is missing (no description yet): only what is there.
  await expect(panel.getByText(/No description has been written/)).toHaveCount(0);
  await expect(panel.getByRole("link", { name: /Page \d+ of the original/ })).toBeVisible();
  await expectNoAxeViolations(page);

  // The Visual Explorer keeps the figure on screen beside what is known about it.
  await figure.getByRole("link", { name: "Explore structure" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /Figure 1/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Elements printed in the figure" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Underlying data" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Mentioned in the text" })).toHaveCount(0);
  await expect
    .poll(() => page.getByRole("img").first().evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0);
  await expectNoAxeViolations(page);
});

test("search finds words in the document and the view can show the original", async ({ page }) => {
  await uploadAndOpen(page);
  const search = page.getByRole("searchbox", { name: "Search in this document" });
  // Results appear as you type, like a browser's find bar; Enter moves to the next.
  await search.fill("table");
  await expect(page.locator(".doc-search-status")).toHaveText(/^\d+ of \d+$/);
  await page.getByRole("button", { name: "Next result" }).click();
  await expect(page.locator(".doc-search-status")).toHaveText(/^\d+ of \d+$/);

  await page.getByRole("radio", { name: "Side by side" }).check();
  await expect(page.locator('iframe[title="Original PDF"]')).toBeAttached();
  await expect(page.getByRole("heading", { level: 2, name: "1 Introduction" })).toBeVisible();
  await page.getByRole("radio", { name: "Accessible" }).check();
  await expect(page.locator('iframe[title="Original PDF"]')).toHaveCount(0);
});

test("the example document opens from the workspace", async ({ page }) => {
  await page.goto("/workspace");
  await page.getByRole("button", { name: "Open the example" }).click();
  await openWhenReady(page);
  await expect(
    page.getByRole("heading", { level: 1, name: "Accessible Reading of Scientific Papers" }),
  ).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: /Delete “Accessible Reading/ }).click();
  await expect(page).toHaveURL(/\/workspace$/);
});

test("a code listing can be edited, compared and restored to the document's code", async ({ page }) => {
  // A generated notebook (the API tests' fixture): R code, printed output, prose.
  const dir = path.resolve("test-results/fixtures");
  mkdirSync(dir, { recursive: true });
  const file = path.join(dir, "notebook.pdf");
  execFileSync(
    path.resolve("../../services/api/.venv/bin/python"),
    [
      "-c",
      "import sys; sys.path.insert(0, 'tests'); from test_code_and_entries import notebook; " +
        `open(${JSON.stringify(file)}, 'wb').write(notebook())`,
    ],
    { cwd: path.resolve("../../services/api") },
  );
  await page.goto("/workspace");
  await page.getByLabel("Choose a document").setInputFiles(file);
  await page.getByRole("button", { name: "Open in AccessLayer" }).click();
  await openWhenReady(page);
  await expect(page.getByRole("heading", { level: 1, name: /Homework 3/ })).toBeVisible();

  // Code is text in an editor, not a picture; printed output is kept apart.
  const listing = page.getByRole("region", { name: /^R code, listing 1/ });
  const editor = listing.getByRole("textbox", { name: "R code, listing 1, editable" });
  await expect(editor).toContainText("library(dplyr)");
  await expect(page.getByRole("figure", { name: "Printed output" })).toContainText("# A tibble");
  await expectNoAxeViolations(page);

  // Edit: the listing says so and shows what changed.
  await editor.click();
  await page.keyboard.press("ControlOrMeta+End");
  await page.keyboard.type("\nprint(scores)");
  await expect(listing.getByText("Edited", { exact: true })).toBeVisible();
  await listing.getByRole("button", { name: "Changes" }).click();
  await expect(listing.locator(".code-diff")).toContainText("print(scores)");
  await expectNoAxeViolations(page);

  // The edit survives a reload (kept in this browser), and restoring brings the document's code back.
  await page.reload();
  const again = page.getByRole("region", { name: /^R code, listing 1/ });
  await expect(again.getByText("Edited", { exact: true })).toBeVisible();
  await again.getByRole("button", { name: "Restore original" }).click();
  await expect(again.getByText("Edited", { exact: true })).toHaveCount(0);
  await expect(again.getByRole("textbox")).not.toContainText("print(scores)");
});

test("signing in is required, and each account sees only its own documents", async ({ browser, page }) => {
  const url = await uploadAndOpen(page);

  const visitor = await browser.newContext();
  const other = await visitor.newPage();
  await other.goto(url);
  await expect(other).toHaveURL(/\/signin\?next=/);
  await expect(other.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
  await expectNoAxeViolations(other);

  // A wrong password is said next to the field, which takes focus.
  await other.getByLabel("Email").fill("nobody@example.org");
  await other.getByLabel("Password").fill("not the password");
  await other.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(other.locator(".error-text")).toHaveText("That email and password don't match an account.");
  await expect(other.getByLabel("Password")).toBeFocused();

  await other.getByRole("button", { name: "Create an account" }).click();
  await expect(other.getByRole("heading", { level: 1, name: "Create your account" })).toBeFocused();
  await expectNoAxeViolations(other);
  await other.getByLabel("Email").fill(newEmail());
  await other.getByLabel("Password").fill(PASSWORD);
  await other.getByRole("button", { name: "Create account" }).click();

  // Back to the page they asked for, which is not theirs.
  await expect(other.getByRole("heading", { level: 1, name: "Accessible Reading of Scientific Papers" }))
    .toHaveCount(0);
  await expect(other.getByRole("heading", { level: 1, name: "We couldn’t find that page" })).toBeVisible();
  await other.goto("/workspace");
  await expect(other.getByText("Nothing here yet.")).toBeVisible();

  await other.getByRole("button", { name: "Sign out" }).click();
  await expect(other).toHaveURL(/\/signin/);
  await other.goto("/workspace");
  await expect(other).toHaveURL(/\/signin\?next=%2Fworkspace/);
  await visitor.close();
});
