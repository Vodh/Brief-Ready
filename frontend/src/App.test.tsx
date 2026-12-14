import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import App from "./App";
import { EXAMPLE_REQUEST } from "./lib/example";
import { BLOCKERS, QUEUE, SESSION } from "./test/fixtures";

function mockApi(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    "GET /api/health": {
      status: "ok",
      llm_provider_order: ["fixture"],
      configured_providers: ["fixture"],
      active_provider: "fixture",
      fixture_mode: true,
    },
    "POST /api/analyze": { ...SESSION, used_saved_responses: true },
    [`GET /api/sessions/${SESSION.session_id}/questions`]: {
      queue: QUEUE,
      questions: SESSION.questions,
      blockers: BLOCKERS,
    },
    [`GET /api/sessions/${SESSION.session_id}/brief`]: {
      markdown: "# Project brief (draft)",
      data: {},
    },
    ...overrides,
  };
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const body = routes[key];
    if (body instanceof Response) return body;
    if (body === undefined) {
      return new Response(JSON.stringify({ detail: `no mock for ${key}` }), { status: 404 });
    }
    return new Response(JSON.stringify(body), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("shows Demo mode when the server only has saved responses", async () => {
    mockApi();
    render(<App />);
    expect(await screen.findByTitle("Saved responses only")).toHaveTextContent("Demo mode");
  });

  it("analyses a request and shows the questions grouped by status", async () => {
    const fetchMock = mockApi();
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /Try the example/ }));
    await userEvent.click(screen.getByRole("button", { name: /Analyse request/ }));

    expect(
      await screen.findByRole("heading", { name: "Here’s what we found" }),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/analyze",
      expect.objectContaining({ body: JSON.stringify({ text: EXAMPLE_REQUEST }) }),
    );
    // rule 10: saved responses are labelled
    expect(screen.getByText(/responses recorded earlier/)).toBeInTheDocument();
    // the original is shown unchanged
    expect(screen.getByTestId("original-text")).toHaveTextContent(SESSION.original_text);
    // guided view: one question at a time, the most important Missing one first
    expect(screen.getByText(/^Step 1 of \d+$/)).toBeInTheDocument();
    expect(screen.getAllByText(QUEUE[0]!.text).length).toBeGreaterThan(0);
    expect(screen.getByText("★ Most important")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Compare answers/ })).toBeInTheDocument();
    // nothing is answered for the user
    expect(screen.getByText(/^0 of \d+ answered/)).toBeInTheDocument();

    // "All questions" shows them grouped Missing → Unclear → Confirmed, each with a count
    await userEvent.click(screen.getByRole("button", { name: "All questions" }));
    const groups = (await screen.findAllByRole("heading", { level: 3 }))
      .map((h) => h.textContent ?? "")
      .filter((t) => /^\W*(Missing|Unclear|Confirmed)\s*\(\d+\)/.test(t));
    expect(groups.map((t) => t.replace(/[^A-Za-z]/g, ""))).toEqual(
      expect.arrayContaining(["Missing"]),
    );
    expect(groups.findIndex((t) => t.includes("Missing"))).toBe(0);
    const first = within(screen.getByRole("region", { name: /^Missing/ })).getAllByRole(
      "listitem",
    )[0]!;
    expect(first).toHaveTextContent(QUEUE[0]!.text);
    expect(first).toHaveTextContent("Most important");
  });

  it("opens the brief from Build brief, with the Markdown to edit and export", async () => {
    mockApi({
      [`GET /api/sessions/${SESSION.session_id}/brief`]: {
        markdown: "# Project brief (draft)\n\n## Summary\n\n- Goal: **To be confirmed**",
        data: {
          fields: { Goal: "To be confirmed" },
          checklist: ["Shopping cart and checkout (client answer to Q-015)"],
          to_confirm: [
            { label: "Product catalogue", where: "ask Q-013" },
            { label: "Order confirmation emails", where: "not asked yet" },
          ],
        },
      },
    });
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /Try the example/ }));
    await userEvent.click(screen.getByRole("button", { name: /Analyse request/ }));
    await userEvent.click(await screen.findByRole("button", { name: /^Build brief/ }));
    expect(await screen.findByRole("heading", { name: "Your project brief" })).toBeInTheDocument();
    expect(await screen.findByLabelText("Brief (Markdown, editable)")).toHaveValue(
      "# Project brief (draft)\n\n## Summary\n\n- Goal: **To be confirmed**",
    );
    expect(screen.getByRole("button", { name: "Copy Markdown" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Must implement/ })).toBeInTheDocument();
    // Store parts not agreed yet are named, never "[object Object]" (live review, 2026-12-12).
    expect(
      screen.getByText(
        /Product catalogue \(ask Q-013\), Order confirmation emails \(not asked yet\)/,
      ),
    ).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent("[object Object]");
    await userEvent.keyboard("{Escape}");
    expect(
      await screen.findByRole("heading", { name: "Here’s what we found" }),
    ).toBeInTheDocument();
  });

  it("shows a server refusal as an error message", async () => {
    const refusal = { detail: "The AI analysis is unavailable right now. Nothing was generated." };
    mockApi({ "POST /api/analyze": new Response(JSON.stringify(refusal), { status: 503 }) });
    render(<App />);
    await userEvent.type(screen.getByLabelText("Paste the client’s request"), "A request");
    await userEvent.click(screen.getByRole("button", { name: /Analyse request/ }));
    expect(await screen.findByText(/Nothing was generated/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Here’s what we found" })).not.toBeInTheDocument();
  });

  it("compares what each answer would change, then records the chosen one", async () => {
    const q = QUEUE[0]!;
    const outcome = (label: string, summary: string[]) => ({
      label,
      value: label,
      custom: false,
      current: false,
      note: `Trade-off for ${label}`,
      suggested: label === q.suggested_answer,
      error: null,
      summary,
      settles: [],
      reopens: [],
      hides: [],
      shows: [],
      asks: [],
      easier_follow_up: false,
      flags: [],
      conflicts: [],
      clears_conflicts: [],
      builds: [],
      excludes: [],
      must_implement: [],
      open_before: 5,
      open_after: 3,
    });
    const answerKey = `POST /api/sessions/${SESSION.session_id}/questions/${q.id}/answer`;
    const fetchMock = mockApi({
      [`GET /api/sessions/${SESSION.session_id}/questions/${q.id}/what-if`]: {
        target_id: q.id,
        title: q.text,
        outcomes: q.options.map((o) => outcome(o, [`If ${o}: 2 questions no longer needed.`])),
      },
      [answerKey]: { session: SESSION, decision_id: "DEC-001", blockers: [], queue: QUEUE },
    });
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /Try the example/ }));
    await userEvent.click(screen.getByRole("button", { name: /Analyse request/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Compare answers/ }));
    const last = q.options.at(-1)!;
    expect(await screen.findByText(`If ${last}: 2 questions no longer needed.`)).toBeVisible();
    expect(screen.getByText(/A preview: nothing is saved until you choose/i)).toBeInTheDocument();
    // previews record nothing
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/answer"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: `Choose “${last}”` }));
    const sent = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/answer"));
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({ value: last, custom: false });
  });

  it("asks an easier follow-up when the answer was too vague", async () => {
    const q = QUEUE[0]!;
    const answered = {
      ...q,
      state: "answered" as const,
      answer: {
        value: "not sure, maybe",
        not_decided: false,
        custom: true,
        source_type: "client_answer" as const,
        answered_at: "2026-12-12T10:00:00Z",
      },
    };
    const follow = {
      ...q,
      id: "Q-099",
      text: "Which of these is closest?",
      parent_question_id: q.id,
      follow_up_round: 1,
      suggested_answer: null,
      state: "open" as const,
    };
    const after = {
      ...SESSION,
      questions: [...SESSION.questions.map((x) => (x.id === q.id ? answered : x)), follow],
    };
    mockApi({
      [`POST /api/sessions/${SESSION.session_id}/questions/${q.id}/answer`]: {
        session: after,
        decision_id: "DEC-001",
        blockers: [],
        queue: [follow],
      },
    });
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /Try the example/ }));
    await userEvent.click(screen.getByRole("button", { name: /Analyse request/ }));
    await screen.findByRole("heading", { name: "Here’s what we found" });
    await userEvent.click(screen.getByLabelText("Something else…"));
    await userEvent.type(screen.getByPlaceholderText("Type your answer"), "not sure, maybe");
    await userEvent.click(screen.getByRole("button", { name: "Save answer" }));
    expect(await screen.findByText(/Let’s pin that down/)).toBeInTheDocument();
    expect(screen.getByText(/Easier question 1 of 3/)).toBeInTheDocument();
    expect(screen.getAllByText("Which of these is closest?").length).toBeGreaterThan(0);
  });
});
