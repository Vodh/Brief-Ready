// A small Markdown renderer for the brief preview and PDF. It covers what the brief template uses
// (headings, quotes, tables, lists, checkboxes, bold, italic, code) and builds React elements, so
// every piece of text is escaped by React. No HTML from the brief is ever rendered as HTML.

import type { ReactNode } from "react";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "quote"; lines: string[] }
  | { kind: "table"; header: string[]; rows: string[][] }
  | { kind: "list"; items: ListItem[]; ordered: boolean }
  | { kind: "paragraph"; text: string };

interface ListItem {
  text: string;
  checkbox: boolean | null; // null: not a checkbox item
  children: ListItem[];
  ordered: boolean;
}

const LIST_RE = /^(\s*)([-*]|\d+\.)\s+(.*)$/;

function splitRow(line: string): string[] {
  const inner = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return inner.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
}

export function parseMarkdown(md: string): Block[] {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i] ?? "";
    if (!line.trim()) {
      i += 1;
      continue;
    }
    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1]?.length ?? 1, text: heading[2] ?? "" });
      i += 1;
      continue;
    }
    if (line.startsWith(">")) {
      const quote: string[] = [];
      while (i < lines.length && (lines[i] ?? "").startsWith(">")) {
        quote.push((lines[i] ?? "").replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push({ kind: "quote", lines: quote });
      continue;
    }
    if (line.trim().startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && (lines[i] ?? "").trim().startsWith("|")) {
        const row = lines[i] ?? "";
        if (!/^\s*\|[\s:|-]+\|\s*$/.test(row)) rows.push(splitRow(row));
        i += 1;
      }
      const [header = [], ...body] = rows;
      blocks.push({ kind: "table", header, rows: body });
      continue;
    }
    if (LIST_RE.test(line)) {
      const top: ListItem[] = [];
      const stack: { indent: number; items: ListItem[] }[] = [{ indent: 0, items: top }];
      let ordered = false;
      while (i < lines.length) {
        const m = LIST_RE.exec(lines[i] ?? "");
        if (!m) {
          if (!(lines[i] ?? "").trim()) {
            // A blank line inside a list only continues it if the next line is a list item.
            if (LIST_RE.test(lines[i + 1] ?? "")) {
              i += 1;
              continue;
            }
          }
          break;
        }
        const indent = (m[1] ?? "").length;
        const marker = m[2] ?? "-";
        // A top-level item of the other kind (numbered vs bullet) starts a new list.
        const first = top[0];
        if (indent === 0 && first && first.ordered !== /\d/.test(marker)) break;
        let text = m[3] ?? "";
        let checkbox: boolean | null = null;
        const box = /^\[( |x|X)\]\s+(.*)$/.exec(text);
        if (box) {
          checkbox = box[1] !== " ";
          text = box[2] ?? "";
        }
        const item: ListItem = { text, checkbox, children: [], ordered: /\d/.test(marker) };
        while (stack.length > 1 && indent < (stack[stack.length - 1]?.indent ?? 0)) stack.pop();
        const current = stack[stack.length - 1];
        const parentItems = current?.items ?? top;
        if (indent > (current?.indent ?? 0) && parentItems.length > 0) {
          const parent = parentItems[parentItems.length - 1];
          if (parent) {
            parent.children.push(item);
            stack.push({ indent, items: parent.children });
          }
        } else {
          parentItems.push(item);
          if (parentItems === top && top.length === 1) ordered = item.ordered;
        }
        i += 1;
      }
      blocks.push({ kind: "list", items: top, ordered });
      continue;
    }
    const para: string[] = [];
    while (i < lines.length) {
      const l = lines[i] ?? "";
      if (!l.trim() || /^(#{1,6}\s|>|\s*\|)/.test(l) || LIST_RE.test(l)) break;
      para.push(l.trim());
      i += 1;
    }
    blocks.push({ kind: "paragraph", text: para.join(" ") });
  }
  return blocks;
}

/** **bold**, *italic* and `code`; everything else is plain (escaped) text. */
export function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let last = 0;
  let key = 0;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) out.push(<strong key={key++}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) out.push(<code key={key++}>{tok.slice(1, -1)}</code>);
    else out.push(<em key={key++}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function List({ items, ordered }: { items: ListItem[]; ordered: boolean }) {
  const Tag = ordered ? "ol" : "ul";
  return (
    <Tag className={`my-2 space-y-1 pl-6 ${ordered ? "list-decimal" : "list-disc"}`}>
      {items.map((item, idx) => (
        <li key={idx} className={item.checkbox !== null ? "list-none -ml-6" : ""}>
          {item.checkbox !== null && (
            <span aria-hidden="true" className="mr-2 font-mono">
              {item.checkbox ? "☑" : "☐"}
            </span>
          )}
          {item.checkbox !== null && (
            <span className="sr-only">{item.checkbox ? "Done: " : "To do: "}</span>
          )}
          {inline(item.text)}
          {item.children.length > 0 && (
            <List items={item.children} ordered={item.children[0]?.ordered ?? false} />
          )}
        </li>
      ))}
    </Tag>
  );
}

const HEADING_STYLE: Record<number, string> = {
  1: "mt-2 mb-4 text-3xl font-extrabold tracking-tight",
  2: "mt-8 mb-3 border-b border-slate-200 pb-1 text-xl font-bold",
  3: "mt-6 mb-2 text-lg font-bold",
};

export function MarkdownView({ markdown }: { markdown: string }) {
  return (
    <div className="text-[15px] leading-7 text-slate-800">
      {parseMarkdown(markdown).map((b, idx) => {
        switch (b.kind) {
          case "heading": {
            const level = Math.min(b.level, 3);
            const Tag = `h${level}` as "h1" | "h2" | "h3";
            return (
              <Tag key={idx} className={HEADING_STYLE[level]}>
                {inline(b.text)}
              </Tag>
            );
          }
          case "quote":
            return (
              <blockquote
                key={idx}
                className="my-3 border-l-4 border-violet-300 bg-violet-50/60 px-4 py-2 text-slate-700"
              >
                {b.lines.map((l, j) => (
                  <p key={j}>{inline(l)}</p>
                ))}
              </blockquote>
            );
          case "table":
            return (
              <div key={idx} className="my-3 overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr>
                      {b.header.map((h, j) => (
                        <th
                          key={j}
                          scope="col"
                          className="border border-slate-200 bg-slate-100 px-3 py-1.5 font-semibold"
                        >
                          {inline(h)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {b.rows.map((row, r) => (
                      <tr key={r}>
                        {row.map((c, j) => (
                          <td key={j} className="border border-slate-200 px-3 py-1.5 align-top">
                            {inline(c)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case "list":
            return <List key={idx} items={b.items} ordered={b.ordered} />;
          default:
            return (
              <p key={idx} className="my-2">
                {inline(b.text)}
              </p>
            );
        }
      })}
    </div>
  );
}
