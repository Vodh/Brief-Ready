import { render, screen, within } from "@testing-library/react";

import { MarkdownView, parseMarkdown } from "./markdown";

const BRIEF = `# Project brief (draft)

> Note: saved responses.

## Summary

| Field | Value |
|---|---|
| Goal | A bakery \\| shop |
| Budget | **To be confirmed** |

1. Pay how? **To be confirmed.**
   - Suggested for beginners: In person (AI suggestion, not agreed)
2. Launch date?

- [ ] Menu page
- [x] About page

Plain *italic* and \`code\` text.`;

describe("parseMarkdown", () => {
  it("reads the block types the brief template uses", () => {
    const blocks = parseMarkdown(BRIEF);
    expect(blocks.map((b) => b.kind)).toEqual([
      "heading",
      "quote",
      "heading",
      "table",
      "list",
      "list",
      "paragraph",
    ]);
    const table = blocks[3];
    expect(table?.kind === "table" && table.rows[0]).toEqual(["Goal", "A bakery | shop"]);
    const ordered = blocks[4];
    expect(ordered?.kind === "list" && ordered.items[0]?.children).toHaveLength(1);
  });
});

describe("MarkdownView", () => {
  it("renders headings, tables, nested lists and checkboxes", () => {
    render(<MarkdownView markdown={BRIEF} />);
    expect(screen.getByRole("heading", { level: 1, name: "Project brief (draft)" })).toBeVisible();
    const table = screen.getByRole("table");
    expect(within(table).getByText("A bakery | shop")).toBeInTheDocument();
    expect(within(table).getByText("To be confirmed").tagName).toBe("STRONG");
    expect(screen.getByText(/Suggested for beginners/)).toBeInTheDocument();
    expect(screen.getByText("italic").tagName).toBe("EM");
    expect(screen.getByText("code").tagName).toBe("CODE");
    expect(screen.getByText(/Menu page/)).toBeInTheDocument();
  });

  it("never renders HTML from the brief", () => {
    const { container } = render(
      <MarkdownView markdown={'Hello <img src=x onerror="alert(1)"> **<b>bold</b>**'} />,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container).toHaveTextContent('<img src=x onerror="alert(1)">');
  });
});
