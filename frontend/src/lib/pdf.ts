// Builds the brief as a real PDF file in the browser, so "Download PDF" saves a file straight away
// instead of opening the print dialog. No dependency: it lays out the parsed Markdown (headings,
// quotes, lists, checkboxes, tables, bold/italic/code) on A4 pages with the PDF standard fonts
// (Helvetica, Courier). Those fonts only cover Western European characters, so text is mapped to
// that set first: "₹" is written as "Rs." and anything the fonts cannot show becomes "?".

import { parseMarkdown } from "./markdown";

type Font = "F1" | "F2" | "F3" | "F4"; // regular, bold, italic, mono
interface Run {
  text: string;
  font: Font;
}
type Color = [number, number, number];

const PAGE_W = 595.28;
const PAGE_H = 841.89;
const MARGIN = 54;
const TOP = PAGE_H - MARGIN;
const BOTTOM = MARGIN + 18; // room for the page number
const WIDTH = PAGE_W - 2 * MARGIN;

const INK: Color = [0.12, 0.16, 0.22];
const MUTED: Color = [0.33, 0.4, 0.47];
const LINE: Color = [0.8, 0.85, 0.88];
const FILL: Color = [0.94, 0.96, 0.97];
const ACCENT: Color = [0.27, 0.48, 0.62];

// Advance widths (1/1000 em) of Helvetica and Helvetica-Bold for ASCII 32-126, from the Adobe
// font metrics. Helvetica-Oblique has the same widths as Helvetica; Courier is 600 throughout.
const REGULAR = [
  278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556,
  556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667,
  611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667,
  667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500,
  222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
];
const BOLD = [
  278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556,
  556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667,
  611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667,
  667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556,
  278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584,
];
// WinAnsiEncoding codes 128-159 that differ from Latin-1, with their Helvetica widths.
const WIN_ANSI: Record<string, [number, number, number]> = {
  "€": [0x80, 556, 556],
  "…": [0x85, 1000, 1000],
  "‘": [0x91, 222, 278],
  "’": [0x92, 222, 278],
  "“": [0x93, 333, 500],
  "”": [0x94, 333, 500],
  "•": [0x95, 350, 350],
  "–": [0x96, 556, 556],
  "—": [0x97, 1000, 1000],
};
const REPLACE: Record<string, string> = {
  "₹": "Rs.",
  "‑": "-", // non-breaking hyphen
  "‐": "-",
  "−": "-",
  " ": " ",
  " ": " ",
  " ": " ",
  "✓": "",
  "✔": "",
  "☐": "",
  "☑": "",
  "→": "->",
  "←": "<-",
  "×": "x",
};

/** Text the standard fonts can show: replacements applied, unknown characters as "?". */
export function toWinAnsi(text: string): string {
  let out = "";
  for (const ch of text.normalize("NFC")) {
    const r = REPLACE[ch];
    if (r !== undefined) out += r;
    else if (WIN_ANSI[ch]) out += ch;
    else {
      const c = ch.codePointAt(0) ?? 63;
      out += (c >= 32 && c <= 126) || (c >= 160 && c <= 255) ? ch : "?";
    }
  }
  return out;
}

function charWidth(ch: string, font: Font): number {
  if (font === "F4") return 600;
  const bold = font === "F2";
  const c = ch.charCodeAt(0);
  if (c >= 32 && c <= 126) return (bold ? BOLD : REGULAR)[c - 32] ?? 556;
  const w = WIN_ANSI[ch];
  if (w) return bold ? w[2] : w[1];
  return bold ? 611 : 556;
}

export function textWidth(text: string, font: Font, size: number): number {
  let w = 0;
  for (const ch of text) w += charWidth(ch, font);
  return (w * size) / 1000;
}

/** A PDF literal string: ( ) \ escaped, bytes above 126 as octal, so the file stays ASCII. */
function pdfString(text: string): string {
  let out = "(";
  for (const ch of text) {
    if (ch === "(" || ch === ")" || ch === "\\") out += `\\${ch}`;
    else {
      const w = WIN_ANSI[ch];
      const code = w ? w[0] : ch.charCodeAt(0);
      out += code > 126 ? `\\${code.toString(8).padStart(3, "0")}` : ch;
    }
  }
  return `${out})`;
}

/** **bold**, *italic* and `code` as font runs (mirrors `inline` in markdown.tsx). */
export function runs(text: string, base: Font = "F1"): Run[] {
  const out: Run[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let last = 0;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index), font: base });
    const tok = m[0];
    if (tok.startsWith("**")) out.push({ text: tok.slice(2, -2), font: "F2" });
    else if (tok.startsWith("`")) out.push({ text: tok.slice(1, -1), font: "F4" });
    else out.push({ text: tok.slice(1, -1), font: base === "F2" ? "F2" : "F3" });
    last = m.index + tok.length;
  }
  if (last < text.length) out.push({ text: text.slice(last), font: base });
  return out.map((r) => ({ ...r, text: toWinAnsi(r.text) })).filter((r) => r.text);
}

type Line = Run[];

/** Word-wraps runs into lines no wider than `width`; a word longer than a line is split. */
export function wrap(input: Run[], width: number, size: number): Line[] {
  const lines: Line[] = [];
  let line: Run[] = [];
  let used = 0;
  const push = (text: string, font: Font) => {
    const prev = line[line.length - 1];
    if (prev && prev.font === font) prev.text += text;
    else line.push({ text, font });
    used += textWidth(text, font, size);
  };
  const breakLine = () => {
    const prev = line[line.length - 1];
    if (prev) prev.text = prev.text.replace(/ +$/, "");
    lines.push(line.filter((r) => r.text));
    line = [];
    used = 0;
  };
  for (const r of input) {
    for (const token of r.text.split(/( +)/)) {
      if (!token) continue;
      const w = textWidth(token, r.font, size);
      if (/^ +$/.test(token)) {
        if (line.length) push(token, r.font);
        continue;
      }
      if (used + w > width && line.length) breakLine();
      if (w <= width) {
        push(token, r.font);
        continue;
      }
      let piece = "";
      for (const ch of token) {
        if (used + textWidth(piece + ch, r.font, size) > width && (piece || line.length)) {
          if (piece) push(piece, r.font);
          breakLine();
          piece = "";
        }
        piece += ch;
      }
      if (piece) push(piece, r.font);
    }
  }
  if (line.length || !lines.length) breakLine();
  return lines;
}

const num = (n: number) => (Math.round(n * 100) / 100).toString();
const rgb = ([r, g, b]: Color, op: "rg" | "RG") => `${num(r)} ${num(g)} ${num(b)} ${op}`;

class Layout {
  pages: string[][] = [[]];
  y = TOP;

  get ops(): string[] {
    return this.pages[this.pages.length - 1] ?? [];
  }

  newPage() {
    this.pages.push([]);
    this.y = TOP;
  }

  /** Starts a new page unless `h` points still fit on this one. */
  need(h: number) {
    if (this.y - h < BOTTOM && this.y < TOP) this.newPage();
  }

  text(line: Line, x: number, baseline: number, size: number, color: Color) {
    if (!line.length) return;
    const parts = [`BT ${rgb(color, "rg")}`, `${num(x)} ${num(baseline)} Td`];
    for (const r of line) parts.push(`/${r.font} ${num(size)} Tf ${pdfString(r.text)} Tj`);
    parts.push("ET");
    this.ops.push(parts.join(" "));
  }

  rect(x: number, y: number, w: number, h: number, fill: Color) {
    this.ops.push(`${rgb(fill, "rg")} ${num(x)} ${num(y)} ${num(w)} ${num(h)} re f`);
  }

  box(x: number, y: number, w: number, h: number, stroke: Color, lw = 0.6) {
    this.ops.push(`${rgb(stroke, "RG")} ${num(lw)} w ${num(x)} ${num(y)} ${num(w)} ${num(h)} re S`);
  }

  rule(x1: number, x2: number, y: number, stroke: Color, lw = 0.6) {
    this.ops.push(
      `${rgb(stroke, "RG")} ${num(lw)} w ${num(x1)} ${num(y)} m ${num(x2)} ${num(y)} l S`,
    );
  }

  /** Wrapped text at `x`, `width` wide, page-breaking between lines. `bar` draws a quote bar
   *  beside every line. Returns where the first line went (page and baseline). */
  para(
    input: Run[],
    x: number,
    width: number,
    size: number,
    color: Color,
    lead = 1.45,
    bar?: Color,
  ): { page: number; base: number } {
    const h = size * lead;
    let first: { page: number; base: number } | null = null;
    for (const line of wrap(input, width, size)) {
      this.need(h);
      this.y -= h;
      const base = this.y + (h - size) / 2 + size * 0.22;
      if (bar) this.rect(MARGIN, this.y, 2.5, h, bar);
      this.text(line, x, base, size, color);
      first ??= { page: this.pages.length - 1, base };
    }
    return first ?? { page: this.pages.length - 1, base: this.y };
  }
}

interface Item {
  text: string;
  checkbox: boolean | null;
  children: Item[];
  ordered: boolean;
}

function list(l: Layout, items: Item[], x: number, depth = 0) {
  const size = 10;
  items.forEach((item, i) => {
    const marker = item.checkbox !== null ? "" : item.ordered ? `${i + 1}.` : depth ? "–" : "•";
    const indent = item.checkbox !== null ? 18 : item.ordered ? 20 : 14;
    const at = l.para(runs(item.text), x + indent, WIDTH - (x - MARGIN) - indent, size, INK);
    const ops = l.pages[at.page] ?? l.ops;
    if (item.checkbox !== null) {
      const s = 7.5;
      const y = at.base - 0.5;
      ops.push(`${rgb(MUTED, "RG")} 0.8 w ${num(x + 2)} ${num(y)} ${num(s)} ${num(s)} re S`);
      if (item.checkbox)
        ops.push(
          `${rgb(INK, "RG")} 1 w ${num(x + 3.5)} ${num(y + 3.5)} m ${num(x + 5.5)} ${num(y + 1.5)} l ${num(x + 8.5)} ${num(y + 6.5)} l S`,
        );
    } else {
      const font: Font = item.ordered ? "F2" : "F1";
      const mark = `BT ${rgb(MUTED, "rg")} ${num(x + 2)} ${num(at.base)} Td /${font} ${size} Tf ${pdfString(toWinAnsi(marker))} Tj ET`;
      ops.push(mark);
    }
    if (item.children.length) list(l, item.children, x + indent, depth + 1);
  });
}

function table(l: Layout, header: string[], rows: string[][]) {
  const size = 8.5;
  const pad = 4;
  const lead = size * 1.35;
  const cols = Math.max(header.length, ...rows.map((r) => r.length));
  if (!cols) return;
  // Column widths follow each column's longest cell, capped so long columns share the space.
  const natural = Array.from({ length: cols }, (_, c) =>
    Math.min(
      220,
      Math.max(
        36,
        ...[header, ...rows].map(
          (r) =>
            runs(r[c] ?? "").reduce((w, run) => w + textWidth(run.text, run.font, size), 0) +
            2 * pad,
        ),
      ),
    ),
  );
  const total = natural.reduce((a, b) => a + b, 0);
  const widths = natural.map((w) => (w / total) * WIDTH);
  const cellLines = (row: string[], bold: boolean) =>
    widths.map((w, c) => wrap(runs(row[c] ?? "", bold ? "F2" : "F1"), w - 2 * pad, size));
  const drawRow = (row: string[], head: boolean) => {
    const cells = cellLines(row, head);
    const h = Math.max(...cells.map((c) => c.length)) * lead + 2 * pad;
    if (l.y - h < BOTTOM && l.y < TOP) {
      l.newPage();
      if (!head && header.length) drawRow(header, true);
    }
    const yTop = l.y;
    if (head) l.rect(MARGIN, yTop - h, WIDTH, h, FILL);
    let x = MARGIN;
    cells.forEach((lines, c) => {
      lines.forEach((line, k) => {
        const base = yTop - pad - (k + 1) * lead + (lead - size) / 2 + size * 0.22;
        l.text(line, x + pad, base, size, INK);
      });
      l.box(x, yTop - h, widths[c] ?? 0, h, LINE, 0.5);
      x += widths[c] ?? 0;
    });
    l.y = yTop - h;
  };
  if (header.length) drawRow(header, true);
  for (const r of rows) drawRow(r, false);
}

/** Lays out the brief Markdown; returns one content stream per page. */
export function layout(markdown: string): string[] {
  const l = new Layout();
  const blocks = parseMarkdown(markdown);
  blocks.forEach((b, i) => {
    const first = i === 0;
    switch (b.kind) {
      case "heading": {
        const size = b.level === 1 ? 20 : b.level === 2 ? 13.5 : 11.5;
        const gap = first ? 0 : b.level === 1 ? 10 : b.level === 2 ? 16 : 10;
        l.need(gap + size * 1.4 + 40); // keep a heading with the start of its section
        if (l.y < TOP) l.y -= gap;
        l.para(runs(b.text, "F2"), MARGIN, WIDTH, size, INK, 1.3);
        if (b.level === 2) {
          l.y -= 3;
          l.rule(MARGIN, MARGIN + WIDTH, l.y, LINE, 0.8);
        }
        l.y -= 6;
        break;
      }
      case "paragraph":
        if (blocks[i + 1]?.kind === "list" || blocks[i + 1]?.kind === "table") l.need(60);
        l.para(runs(b.text), MARGIN, WIDTH, 10, INK);
        l.y -= 6;
        break;
      case "quote": {
        for (const line of b.lines) {
          if (line.trim()) l.para(runs(line), MARGIN + 12, WIDTH - 16, 9.5, MUTED, 1.45, ACCENT);
          else if (l.y < TOP) {
            l.rect(MARGIN, l.y - 5, 2.5, 5, ACCENT);
            l.y -= 5;
          }
        }
        l.y -= 8;
        break;
      }
      case "list":
        list(l, b.items, MARGIN);
        l.y -= 6;
        break;
      case "table":
        table(l, b.header, b.rows);
        l.y -= 10;
        break;
    }
  });
  const n = l.pages.length;
  return l.pages.map((ops, p) => {
    const label = toWinAnsi(`Page ${p + 1} of ${n}`);
    const w = textWidth(label, "F1", 8);
    const footer = `BT ${rgb(MUTED, "rg")} ${num(PAGE_W - MARGIN - w)} ${num(MARGIN - 6)} Td /F1 8 Tf ${pdfString(label)} Tj ET`;
    return [...ops, footer].join("\n");
  });
}

/** The whole PDF file as an ASCII string (PDF 1.4, uncompressed). */
export function buildPdf(markdown: string, title = "Project brief"): string {
  const pages = layout(markdown);
  const objects: string[] = [];
  const add = (body: string) => objects.push(body) && objects.length;
  const catalog = add("<< /Type /Catalog /Pages 2 0 R >>");
  add(""); // pages tree, filled in below
  const fonts = (
    [
      ["F1", "Helvetica"],
      ["F2", "Helvetica-Bold"],
      ["F3", "Helvetica-Oblique"],
      ["F4", "Courier"],
    ] as const
  ).map(
    ([name, base]) =>
      [
        name,
        add(`<< /Type /Font /Subtype /Type1 /BaseFont /${base} /Encoding /WinAnsiEncoding >>`),
      ] as const,
  );
  const fontRes = fonts.map(([name, id]) => `/${name} ${id} 0 R`).join(" ");
  const kids = pages.map((stream) => {
    const content = add(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`);
    return add(
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_W} ${PAGE_H}] /Resources << /Font << ${fontRes} >> >> /Contents ${content} 0 R >>`,
    );
  });
  objects[1] = `<< /Type /Pages /Kids [${kids.map((k) => `${k} 0 R`).join(" ")}] /Count ${kids.length} >>`;
  const info = add(`<< /Title ${pdfString(toWinAnsi(title))} /Producer (BriefReady) >>`);

  let out = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((body, i) => {
    offsets.push(out.length);
    out += `${i + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xref = out.length;
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const o of offsets) out += `${o.toString().padStart(10, "0")} 00000 n \n`;
  out += `trailer\n<< /Size ${objects.length + 1} /Root ${catalog} 0 R /Info ${info} 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return out;
}

/** The brief as a PDF Blob, ready to download. */
export function briefPdf(markdown: string): Blob {
  return new Blob([buildPdf(markdown)], { type: "application/pdf" });
}
