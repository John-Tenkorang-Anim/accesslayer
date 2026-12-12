/**
 * Export notes as a Word document or a PDF.
 *
 * Word: a real .docx built in the browser (the docx library loads only when
 * someone exports). PDF: the notes are laid out in a hidden frame and the
 * browser's print dialog saves them ("Save as PDF"), which keeps the text
 * selectable and tagged for screen readers.
 */

export type NoteSection = {
  title: string;
  items: { quote: string | null; note: string | null }[];
};

function fileName(title: string, ext: string): string {
  const base = title.replace(/[^\w]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "document";
  return `${base}-notes.${ext}`;
}

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function exportWord(title: string, sections: NoteSection[]): Promise<void> {
  const { Document, HeadingLevel, Packer, Paragraph, TextRun, BorderStyle } = await import("docx");
  const children = [
    new Paragraph({ text: `Notes: ${title}`, heading: HeadingLevel.TITLE }),
  ];
  for (const section of sections) {
    children.push(new Paragraph({ text: section.title, heading: HeadingLevel.HEADING_2 }));
    for (const item of section.items) {
      if (item.quote) {
        children.push(
          new Paragraph({
            children: [new TextRun({ text: item.quote, italics: true, color: "6B6B70", size: 20 })],
            indent: { left: 360 },
            border: { left: { style: BorderStyle.SINGLE, size: 12, color: "C8C8CD", space: 8 } },
            spacing: { after: item.note ? 60 : 200 },
          }),
        );
      }
      if (item.note) {
        children.push(new Paragraph({ children: [new TextRun({ text: item.note, size: 24 })], spacing: { after: 240 } }));
      }
    }
  }
  const doc = new Document({ title: `Notes: ${title}`, sections: [{ children }] });
  download(await Packer.toBlob(doc), fileName(title, "docx"));
}

export function exportPdf(title: string, sections: NoteSection[]): void {
  const esc = (t: string) =>
    t.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c] ?? c);
  const body = sections
    .map(
      (s) =>
        `<h2>${esc(s.title)}</h2>` +
        s.items
          .map(
            (i) =>
              (i.quote ? `<blockquote>${esc(i.quote)}</blockquote>` : "") +
              (i.note ? `<p>${esc(i.note).replace(/\n/g, "<br>")}</p>` : ""),
          )
          .join(""),
    )
    .join("");
  const html = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>${esc(fileName(title, "pdf").replace(/\.pdf$/, ""))}</title>
<style>
body{font:12pt/1.55 -apple-system,system-ui,sans-serif;color:#1d1d1f;margin:2cm}
h1{font-size:20pt;margin:0 0 1rem}h2{font-size:13pt;margin:1.5rem 0 .5rem}
blockquote{margin:.25rem 0;padding-left:.75rem;border-left:3px solid #c8c8cd;color:#6b6b70;font-size:10pt}
p{margin:.25rem 0 1rem}
</style></head><body><h1>Notes: ${esc(title)}</h1>${body}</body></html>`;

  const frame = Object.assign(document.createElement("iframe"), { title: "Notes for printing" });
  frame.style.cssText = "position:fixed;width:0;height:0;border:0;right:0;bottom:0";
  document.body.append(frame);
  const win = frame.contentWindow;
  if (!win) return frame.remove();
  win.document.open();
  win.document.write(html);
  win.document.close();
  win.addEventListener("afterprint", () => frame.remove());
  setTimeout(() => {
    win.focus();
    win.print();
  }, 50);
}
