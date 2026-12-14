import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { SessionProvider } from "../state/SessionContext";
import { req, SESSION } from "../test/fixtures";
import { approveBlocker, evidenceText, signOff } from "../lib/review";
import { RequirementTable } from "./RequirementTable";

describe("approveBlocker", () => {
  it("mirrors the server's evidence rule", () => {
    const missing = SESSION.requirements.find((r) => r.status === "missing")!;
    expect(approveBlocker(missing)).toMatch(/No evidence/);
    const confirmed = SESSION.requirements.find((r) => r.status === "confirmed")!;
    expect(approveBlocker(confirmed)).toBeNull();
    const conflict = SESSION.requirements.find((r) => r.flags.includes("conflict"))!;
    expect(approveBlocker(conflict)).toMatch(/conflict/);
    expect(approveBlocker({ ...confirmed, review_state: "approved" })).toMatch(/Already/);
  });
});

describe("signOff", () => {
  it("mirrors the brief: an open conflict outranks Approved", () => {
    const confirmed = SESSION.requirements.find((r) => r.status === "confirmed")!;
    const approved = { ...confirmed, review_state: "approved" as const };
    expect(signOff(approved)).toEqual({ label: "Approved", conflict: false });
    expect(signOff({ ...approved, flags: ["conflict"] })).toEqual({
      label: "Conflict: needs a decision",
      conflict: true,
    });
    expect(signOff({ ...approved, flags: ["conflict"], review_state: "rejected" }).label).toBe(
      "Rejected",
    );
  });

  it("never shows Approved on an item in a conflict (live review, 2026-12-12)", () => {
    const base = SESSION.requirements.find((r) => r.status === "confirmed")!;
    const r = {
      ...base,
      source_type: "client_answer" as const,
      review_state: "approved" as const,
      flags: ["conflict"],
    };
    render(
      <SessionProvider>
        <RequirementTable requirements={[r]} selectedId={r.id} onSelect={() => {}} />
      </SessionProvider>,
    );
    const row = screen.getByRole("button", { name: new RegExp(`^Select ${r.id}`) });
    expect(row).toHaveTextContent("Conflict: needs a decision");
    expect(row).not.toHaveTextContent("Approved");
    expect(screen.queryByText("✓ Approved")).not.toBeInTheDocument();
  });
});

describe("evidenceText", () => {
  it("shows quotes, answers and missing evidence honestly", () => {
    const confirmed = SESSION.requirements.find((r) => r.quote)!;
    expect(evidenceText(confirmed)).toBe(`“${confirmed.quote}”`);
    const missing = SESSION.requirements.find((r) => r.status === "missing")!;
    expect(evidenceText(missing)).toBe("Not in the request");
    expect(
      evidenceText({
        ...missing,
        status: "confirmed",
        source_type: "client_answer",
        linked_questions: ["Q-009"],
      }),
    ).toBe("Client answer to Q-009");
  });
});

describe("RequirementTable", () => {
  const renderTable = (selectedId: string | null = null) =>
    render(
      <SessionProvider>
        <RequirementTable
          requirements={SESSION.requirements}
          selectedId={selectedId}
          onSelect={() => {}}
        />
      </SessionProvider>,
    );

  it("filters by Confirmed, Unclear and Missing, with each count and the status as text", async () => {
    renderTable();
    const n = (s: string) => SESSION.requirements.filter((r) => r.status === s).length;
    expect(
      screen.getByRole("button", { name: `All ${SESSION.requirements.length}` }),
    ).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: `Missing ${n("missing")}` }));
    const rows = screen.getAllByRole("button", { name: /^Select REQ-/ });
    expect(rows).toHaveLength(n("missing"));
    for (const row of rows) expect(row).toHaveTextContent("Missing");
  });

  it("offers no Approve button without evidence, and says why", () => {
    const missing = SESSION.requirements.find((r) => r.status === "missing")!;
    renderTable(missing.id);
    const item = screen
      .getByRole("button", { name: new RegExp(`^Select ${missing.id}(?!\\d)`) })
      .closest("li")!;
    expect(within(item).getAllByText("Missing").length).toBeGreaterThan(0);
    expect(within(item).queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(within(item).getByText(/No evidence yet/)).toBeInTheDocument();
  });

  it("offers Approve all only for items that can be approved", () => {
    const confirmed = req("REQ-001");
    renderTable(confirmed.id);
    const n = SESSION.requirements.filter(
      (r) =>
        r.status === "confirmed" && approveBlocker(r) === null && r.review_state !== "rejected",
    ).length;
    expect(screen.getByRole("button", { name: `✓ Approve all ${n}` })).toBeEnabled();
    const item = screen.getByRole("button", { name: /^Select REQ-001(?!\d)/ }).closest("li")!;
    expect(within(item).getByRole("button", { name: "Approve" })).toBeEnabled();
  });
});
