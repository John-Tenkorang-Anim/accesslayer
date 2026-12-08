# Accessibility

> If AccessLayer itself is inaccessible, the project has failed. ([project plan](../project-plan.md), section 6)

This page records how the application meets that bar, how it is tested, and
the manual checks that automated tests cannot do.

## Design decisions

**Real HTML first.** The reader is rendered on the server as plain semantic
HTML: `h1`–`h6`, `p`, `ul`/`ol`, `figure`/`figcaption`, `table` with
`th scope`, MathML. It works with JavaScript turned off, and every screen
reader's heading, list, table and landmark commands work on it. ARIA is used
only where HTML has no equivalent (`role="group"` for equations, live
regions for status).

**Landmarks and skip link.** A "Skip to main content" link (first Tab stop).
The landing page has `header`, `nav` "Site" and `main`. Inside the app, an
`aside` "AccessLayer" holds `nav` "Main" (and, in the reader, `nav`
"Contents"), then the top bar and `main`; the reader adds an `aside` "Study
panel". The skip link jumps past the sidebar.

**One `h1` per page; levels never skip.** The pipeline repairs heading levels
so the outline is navigable (see `_assign_heading_levels` in
`pipeline/build.py`).

**Native controls.** File input, radio buttons, checkboxes, `<details>` and
`<dialog>` bring keyboard, focus and screen-reader behavior for free. The
drag-and-drop area is an extra, never the only way.

**Predictable focus.**
- After a form error, focus moves to the field, which has `aria-invalid`
  and an associated message.
- The settings dialog returns focus to its button when closed.
- When a deleted document disappears from the list, focus moves to the
  list heading and the deletion is announced.
- When conversion finishes, the result is announced and a link appears.
  The page is never swapped out from under the reader.

**Honest status.** Progress shows the pipeline's real stages, each with a
text state ("done", "in progress", "not needed"), never a fake percentage.
Stage changes are announced politely.

**Nothing by color alone.** AI content carries the words "Written by AI".
Stage icons have text equivalents. Errors start with a title sentence. Links
inside text are underlined; selected options carry a check mark as well as
the accent.

**Restrained color.** The interface is neutral greys around a white reading
surface. One accent (indigo #5856d6, 5.6:1 on white; #5e5ce6 with white text
at 5.1:1 in dark mode) marks only what can be acted on: links, primary
buttons, chosen options. Selection elsewhere is a grey fill. Every value is a
token in `apps/web/styles/tokens.css`, with its contrast written beside it.

**User-controlled presentation** (Reading settings): text size up to 200%,
line spacing, font (including a wide-letter font), light, dark, high-contrast
and sepia colors, line length, tables as a grid or as a list, page markers,
source links, reduced motion. These are capabilities, not disability
"modes" ([project plan](../project-plan.md), section 40). They are applied before first paint, so the page
never flashes in the wrong style.

**Reflow and zoom.** Layout is fluid and in `rem`; pinch-zoom is never
disabled. Wide tables scroll inside a focusable, labeled region (WCAG 1.4.10
allows two-dimensional scrolling for data tables).

**Motion and transparency.** Animations (the stage spinner, panels sliding
in) are off when the OS asks for reduced motion or the setting is on. Frosted
bars and the sidebar become solid when the OS asks for reduced transparency.

**Figures, equations and tables explain themselves.** "Describe figure" and
"Details" are toggle buttons (`aria-pressed`, `aria-controls` the study
panel) that open what is known about the block: caption, words printed in
it, where the text mentions it, and its page in the original. The Visual
Explorer shows the same on its own page, with the figure beside it. Data that
was not recovered is said to be missing, never invented.

**Code you can work with.** A listing is a labelled region ("R code, listing
2, 14 lines") holding an editor that is a named textbox. Tab is left to the
browser so keyboard users never get trapped; indent with Cmd/Ctrl+] and run
with Cmd/Ctrl+Enter. Being edited is said in words ("Edited"), not only by
colour; run progress and results are announced politely; errors keep their
text. Printed output is a `figure` captioned "Printed output" with a focusable
scrolling `pre`. Without JavaScript a listing is plain preformatted text.

**Drawings sit on the page.** Figures have no card behind them. In dark and
high-contrast themes, line drawings (mostly white) are inverted so their lines
stay visible on the dark page; photographs are left as they are.

**Aligned systems read in order.** An optimisation problem is one equation:
its rows are a MathML table with the label ("max", "s.t."), the row and its
own number in separate cells, so a screen reader moves through it row by row,
and the spoken form says each row's number ("equation 47b: …").

**References that stay out of the way.** Citation marks ("[12]") are small
buttons named "Reference 12" that open the reference in a non-modal dialog;
Escape returns focus to the mark. A reading preference hides them entirely,
and read aloud always skips them. The reference list is a native
`<details>` (it opens without JavaScript), each entry links back to where it is
cited, and titles are set apart from authors so the list can be scanned.

**Highlights can be undone the same ways they are made.** Click a highlight
for its menu (color, note, practice card, remove); select over it and the
selection toolbar offers "Remove highlight"; or use the paragraph's •••
menu, or the Notes tab, from the keyboard.

**Study tools without a mouse.** Selecting text shows a toolbar, but every
action in it (highlight, note, explain, ask, copy) is also in the ••• menu
beside each paragraph, which is a real button with a list of buttons. The
study panel uses the ARIA tabs pattern; results of actions ("Highlighted.",
"Copied.") are announced through a polite live region. Highlights are
underlined as well as colored, so they don't rely on color alone.

**Workspace.** Practice shows one question at a time; "Show answer" moves
focus to the answer, and "Again" / "Got it" are ordinary buttons. In the
calculator, each answer is a list item tied to its line ("Line 3, people *
share: 13153.6"), so screen-reader users hear which line produced it; keypad
keys are named by what they do ("divide", "ans (previous answer)"), and the
latest result is announced politely.

**Windows High Contrast.** `forced-colors` styles keep borders and focus
visible.

## Automated tests

`apps/web/e2e/reader.spec.ts` (Playwright + axe-core) runs on every CI build:

- axe (WCAG 2.0/2.1/2.2 A and AA, plus best practices) on the home page, the
  reader, the open settings dialog, and the reader at 200% text in
  high-contrast colors. Zero violations is the bar.
- The skip link is the first Tab stop and becomes visible.
- Form errors focus the field and set `aria-invalid`.
- The outline has one `h1`, and sections are `h2`/`h3`.
- Tables expose column headers and row headers; values are exact.
- Figures are named by their caption; original images load.
- Escape closes settings and focus returns to the button.
- Settings persist across reloads.
- The reader works with JavaScript disabled.
- A code listing is an editable, labelled textbox; an edit is shown as
  "Edited" with its changes, survives a reload, and "Restore original"
  brings back the document's code.

## Manual checklist

Automated tools find a fraction of real problems. Before a release, and
after any reader change, test with real assistive technology.

**VoiceOver (macOS: Cmd+F5) with Safari**
- [ ] Rotor → Headings lists every section, nested correctly.
- [ ] Rotor → Landmarks shows Site, Contents and Main.
- [ ] In a table, Ctrl+Option+arrows announce the column header with each cell.
- [ ] A figure is announced with its caption; "Written by AI" is spoken before the description.
- [ ] Equations: "Read aloud" sounds natural; MathML (when present) is navigable.
- [ ] Conversion progress is announced without moving focus.
- [ ] Settings dialog: announced as a dialog, Escape closes it.

**NVDA (Windows) with Firefox or Chrome**
- [ ] H / 2 / 3 jump through headings; T jumps to tables; D through landmarks.
- [ ] Browse mode reads paragraphs in the original reading order.

**Keyboard only**
- [ ] Every control is reachable with Tab and visibly focused.
- [ ] No keyboard traps (dialog, details, table scroll regions).

**Zoom and reflow**
- [ ] Browser zoom at 400% at 1280px width: no horizontal page scroll (tables excepted).
- [ ] Text size "Largest" plus line spacing "Extra": nothing overlaps or is cut off.

**Low vision**
- [ ] High-contrast and dark colors: all text, borders and focus rings visible.
- [ ] Windows High Contrast (forced colors) mode.

Write down every frustrating interaction (README, day 11). Fix the worst
ones before adding features.

## Known gaps (v0.1)

- Document language is always `en`; non-English papers are announced with the wrong voice.
- Footnotes appear where they sit on the page, not linked from their reference marks.
- Inline math inside paragraphs is not detected; only display equations are.
- Tables are only recovered when PyMuPDF's table finder detects them (ruled tables work best).
- Highlighting part of a paragraph needs a text selection (mouse, touch or
  Shift+arrows in caret browsing); the ••• menu highlights the whole paragraph.
- Vector figures are drawn as SVG with the PDF's own text; the words inside
  them are listed under "Words in the figure", not read inside the image.
