import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { Question } from "../types";
import { QuestionField } from "./QuestionField";

const base: Question = {
  id: "Q-001",
  text: "How should customers pay?",
  type: "multiple_choice",
  options: ["Online", "In person"],
  linked_requirements: [],
  decision_area: "functions_and_content",
  decision_key: "payment_model",
  source_type: "ai_suggestion",
  parent_question_id: null,
  impact: 4,
  risk: 4,
  effort: 1,
  dependents_count: 5,
  priority: 80,
  state: "open",
  hidden_reason: null,
  answer: null,
  history: [],
  explanation: "Online payment needs a payment provider and fees.",
  suggested_answer: "In person",
  suggestion_basis: null,
  option_notes: {},
  follow_up_round: 0,
  proposes: null,
};

describe("QuestionField", () => {
  it("answers a multiple-choice question", async () => {
    const onAnswer = vi.fn();
    render(<QuestionField question={base} busy={false} onAnswer={onAnswer} />);
    const save = screen.getByRole("button", { name: "Save answer" });
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByLabelText("In person"));
    await userEvent.click(save);
    expect(onAnswer).toHaveBeenCalledWith({ value: "In person" });
  });

  it("sends a custom answer outside the options", async () => {
    const onAnswer = vi.fn();
    render(<QuestionField question={base} busy={false} onAnswer={onAnswer} />);
    await userEvent.click(screen.getByLabelText("Something else…"));
    await userEvent.type(screen.getByPlaceholderText("Type your answer"), "Bank transfer");
    await userEvent.click(screen.getByRole("button", { name: "Save answer" }));
    expect(onAnswer).toHaveBeenCalledWith({ value: "Bank transfer", custom: true });
  });

  it("explains the question and offers the suggestion as a one-click choice", async () => {
    const onAnswer = vi.fn();
    render(<QuestionField question={base} busy={false} onAnswer={onAnswer} />);
    expect(screen.getByText(/Online payment needs a payment provider/)).toBeInTheDocument();
    expect(screen.getByText(/only counts once you choose it/)).toBeInTheDocument();
    // nothing is sent until the user presses the button
    expect(onAnswer).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Use this suggestion: In person" }));
    expect(onAnswer).toHaveBeenCalledWith({ value: "In person" });
  });

  it("hides the suggestion when asked, or when there is none", () => {
    const { rerender } = render(
      <QuestionField question={base} busy={false} onAnswer={() => {}} hideSuggestion />,
    );
    expect(screen.queryByRole("button", { name: /Use this suggestion/ })).not.toBeInTheDocument();
    rerender(
      <QuestionField
        question={{ ...base, suggested_answer: null }}
        busy={false}
        onAnswer={() => {}}
      />,
    );
    expect(screen.queryByRole("button", { name: /Use this suggestion/ })).not.toBeInTheDocument();
  });

  it("always offers Not sure yet", async () => {
    const onAnswer = vi.fn();
    render(
      <QuestionField
        question={{ ...base, type: "date", options: [], suggested_answer: null }}
        busy={false}
        onAnswer={onAnswer}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Not sure yet" }));
    expect(onAnswer).toHaveBeenCalledWith({ not_decided: true });
  });

  it("sends yes/no as a boolean", async () => {
    const onAnswer = vi.fn();
    render(
      <QuestionField
        question={{ ...base, type: "yes_no", options: [], suggested_answer: "No" }}
        busy={false}
        onAnswer={onAnswer}
      />,
    );
    await userEvent.click(screen.getByLabelText("No"));
    await userEvent.click(screen.getByRole("button", { name: "Save answer" }));
    expect(onAnswer).toHaveBeenCalledWith({ value: false });
  });
});

describe("QuestionField: trade-offs, grounded suggestions and previews", () => {
  it("shows each answer's trade-off and the request words behind the suggestion", () => {
    render(
      <QuestionField
        question={{
          ...base,
          option_notes: { Online: "Paid at checkout; needs a provider.", "In person": "No fees." },
          suggestion_basis: "pay when they pick up",
        }}
        busy={false}
        onAnswer={vi.fn()}
      />,
    );
    expect(screen.getByRole("radio", { name: /Online Paid at checkout/ })).toBeInTheDocument();
    expect(screen.getByText(/Based on your request:/)).toHaveTextContent("pay when they pick up");
    expect(screen.getByText("Trade-off: No fees.")).toBeInTheDocument(); // the suggestion's note
  });

  it("previews a typed answer before saving it, and saves nothing", async () => {
    const onAnswer = vi.fn();
    const onPreview = vi.fn(async () => ({
      label: "soon",
      value: "soon",
      custom: false,
      current: false,
      note: null,
      suggested: false,
      error: null,
      summary: ["Not specific enough yet: an easier follow-up question would come next."],
      settles: [],
      reopens: [],
      hides: [],
      shows: [],
      asks: [],
      easier_follow_up: true,
      flags: [],
      conflicts: [],
      clears_conflicts: [],
      builds: [],
      excludes: [],
      must_implement: [],
      open_before: 3,
      open_after: 4,
    }));
    render(
      <QuestionField
        question={{ ...base, type: "text", options: [], suggested_answer: null }}
        busy={false}
        onAnswer={onAnswer}
        onPreview={onPreview}
      />,
    );
    const preview = screen.getByRole("button", { name: /What would this change/ });
    expect(preview).toBeDisabled();
    await userEvent.type(screen.getByPlaceholderText("Type your answer"), "soon");
    await userEvent.click(preview);
    expect(onPreview).toHaveBeenCalledWith({ value: "soon", custom: false });
    expect(await screen.findByText(/an easier follow-up question would come next/)).toBeVisible();
    expect(onAnswer).not.toHaveBeenCalled();
  });
});
