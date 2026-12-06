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
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  const summary = results.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`,
  );
  expect(summary, summary.join("\n")).toEqual([]);
}

async function uploadAndOpen(page: Page): Promise<string> {
  await page.goto("/workspace");
  await page.getByLabel("Choose a document").setInputFiles(makeFixturePdf());
  await page.getByRole("button", { name: "Open in AccessLayer" }).click();
  await page.getByRole("link", { name: "Open the document" }).click({ timeout: 45_000 });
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
    page.getByRole("heading", { level: 1, name: "Accessible versions of academic PDFs." }),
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
  const opener = page.getByRole("button", { name: "Reading settings" });
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Reading settings" });
  await expect(dialog).toBeVisible();
  await expectNoAxeViolations(page);

  await dialog.getByLabel("Largest").check();
  await dialog.getByLabel("High contrast").check();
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
  const context = await browser.newContext({ javaScriptEnabled: false });
  const noJs = await context.newPage();
  await noJs.goto(url);
  await expect(noJs.getByRole("heading", { level: 2, name: "1 Introduction" })).toBeVisible();
  await expect(noJs.getByRole("table", { name: /Accuracy and latency/ })).toBeVisible();
  await context.close();
});

test("highlight a paragraph, write a note, and calculate in the workspace", async ({ page }) => {
  await uploadAndOpen(page);

  // Highlight through the paragraph menu (works without a mouse selection).
  const menu = page.getByRole("button", { name: "Actions for this paragraph" }).first();
  await menu.click();
  await page.getByRole("button", { name: "Add a note" }).click();
  const note = page.getByRole("textbox", { name: "Note" });
  await expect(note).toBeFocused();
  await note.fill("Check this against Table 1.");
  await note.press("ControlOrMeta+Enter");
  await expect(page.locator("mark.hl").first()).toBeVisible();
  await expect(page.getByText("Check this against Table 1.")).toBeVisible();
  await expectNoAxeViolations(page);

  // Notes are saved with the document.
  await page.reload();
  await expect(page.locator("mark.hl").first()).toBeVisible();

  // Workspace: each line is calculated, names carry over.
  await page.getByRole("tab", { name: "Workspace" }).click();
  await page.getByRole("textbox", { name: "Workspace" }).fill("people = 120\npeople * 0.25");
  await expect(page.getByRole("list", { name: "Results" })).toContainText("30");
  await expectNoAxeViolations(page);
});

test("a figure explains itself in the Insights panel and opens in the Visual Explorer", async ({ page }) => {
  await uploadAndOpen(page);
  const figure = page.getByRole("figure", { name: /Training loss falls/ });

  // The panel sits beside the text; "Describe figure" shows what is known about it.
  const describe = figure.getByRole("button", { name: "Describe figure" });
  await describe.click();
  await expect(describe).toHaveAttribute("aria-pressed", "true");
  const panel = page.getByRole("complementary", { name: "Study panel" });
  await expect(panel.getByRole("heading", { name: /Figure understanding/ })).toBeVisible();
  await expect(panel.getByText("No description has been written for this figure yet.")).toBeVisible();
  await expect(panel.getByRole("link", { name: /Page \d+ of the original/ })).toBeVisible();
  await expectNoAxeViolations(page);

  // The Visual Explorer keeps the figure on screen beside what is known about it.
  await figure.getByRole("link", { name: "Explore structure" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /Figure 1/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Elements printed in the figure" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Underlying data" })).toBeVisible();
  await expect
    .poll(() => page.getByRole("img").first().evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0);
  await expectNoAxeViolations(page);
});

test("search finds words in the document and the view can show the original", async ({ page }) => {
  await uploadAndOpen(page);
  const search = page.getByRole("searchbox", { name: "Search in this document" });
  await search.fill("table");
  await search.press("Enter");
  await expect(page.locator(".doc-search-status")).toHaveText(/^1 of \d+$/);

  await page.getByRole("radio", { name: "Side by side" }).check();
  await expect(page.locator('iframe[title="Original PDF"]')).toBeAttached();
  await expect(page.getByRole("heading", { level: 2, name: "1 Introduction" })).toBeVisible();
  await page.getByRole("radio", { name: "Accessible" }).check();
  await expect(page.locator('iframe[title="Original PDF"]')).toHaveCount(0);
});

test("the example document opens from the workspace", async ({ page }) => {
  await page.goto("/workspace");
  await page.getByRole("button", { name: "Open the example" }).click();
  await page.getByRole("link", { name: "Open the document" }).click({ timeout: 45_000 });
  await expect(
    page.getByRole("heading", { level: 1, name: "Accessible Reading of Scientific Papers" }),
  ).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: /Delete “Accessible Reading/ }).click();
  await expect(page).toHaveURL(/\/workspace$/);
});
