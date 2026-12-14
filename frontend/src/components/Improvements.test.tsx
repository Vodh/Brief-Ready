import { fireEvent, render, screen } from "@testing-library/react";

import { canInterpret } from "../lib/review";
import { SessionProvider } from "../state/SessionContext";
import { req, SESSION } from "../test/fixtures";
import type { Interpretation, Scenario } from "../types";
import { ImpactFlags } from "./ImpactFlags";
import { InterpretationCards } from "./InterpretationCards";
import { ScenarioCard } from "./ScenarioCard";

const quoted = SESSION.requirements.find((r) => r.quote !== null)!;

const READINGS: Interpretation = {
  requirement_id: quoted.id,
  options: [
    {
      id: "A",
      label: "Instant confirmation",
      description: "Orders are confirmed at once.",
      consequences: ["Needs stock tracking."],
      follow_up: "Do you track stock?",
    },
    {
      id: "B",
      label: "Approval-based request",
      description: "The bakery approves each order.",
      consequences: [],
      follow_up: null,
    },
  ],
  chosen_option_id: null,
  source_type: "ai_suggestion",
};

const SCENARIO: Scenario = {
  id: "SCN-001",
  origin: "bank",
  bank_key: "last_item_two_customers",
  title: "Two customers want the last item",
  situation: "Two customers try to order the same cake at the same moment.",
  responses: [
    {
      id: "first_to_pay",
      label: "First to pay gets it",
      rule: "Stock is held at payment.",
      follow_up: null,
    },
    {
      id: "first_to_order",
      label: "First to order gets it",
      rule: "Stock is held at order.",
      follow_up: null,
    },
  ],
  linked_requirements: [quoted.id],
  decision_area: "functions_and_content",
  chosen_response_id: null,
  source_type: "ai_suggestion",
};

const wrap = (ui: React.ReactNode) => render(<SessionProvider>{ui}</SessionProvider>);

describe("canInterpret", () => {
  it("needs the client's words and an item that is still open", () => {
    const missing = SESSION.requirements.find((r) => r.status === "missing")!;
    expect(canInterpret(missing)).toBe(false);
    expect(canInterpret({ ...quoted, review_state: "rejected" })).toBe(false);
    expect(canInterpret({ ...quoted, status: "confirmed", review_state: "approved" })).toBe(false);
    expect(canInterpret({ ...quoted, review_state: "pending" })).toBe(true);
  });
});

describe("InterpretationCards", () => {
  it("offers to generate readings when there are none", () => {
    wrap(<InterpretationCards r={quoted} interpretation={undefined} />);
    expect(screen.getByRole("button", { name: "Show possible meanings" })).toBeEnabled();
    expect(screen.getByText(/suggestions only/)).toBeInTheDocument();
  });

  it("labels readings as AI suggestions until one is chosen", () => {
    const { rerender } = wrap(<InterpretationCards r={quoted} interpretation={READINGS} />);
    expect(screen.getByText("AI suggestion")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "The client means this" })).toHaveLength(2);
    expect(screen.getByText("Needs stock tracking.")).toBeInTheDocument();
    rerender(
      <SessionProvider>
        <InterpretationCards
          r={quoted}
          interpretation={{ ...READINGS, chosen_option_id: "B", source_type: "user_edit" }}
        />
      </SessionProvider>,
    );
    expect(screen.getByText("✓ Chosen")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "The client means this" })).toBeNull();
    expect(screen.getByText("Your edit")).toBeInTheDocument();
  });
});

describe("ScenarioCard", () => {
  it("needs a response picked before recording, and shows the chosen rule", () => {
    const onSelect = vi.fn();
    const { rerender } = wrap(<ScenarioCard scenario={SCENARIO} onSelectItem={onSelect} />);
    expect(screen.getByText("Standard scenario")).toBeInTheDocument();
    const record = screen.getByRole("button", { name: "Record the client’s choice" });
    expect(record).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/First to order gets it/));
    expect(record).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: quoted.id }));
    expect(onSelect).toHaveBeenCalledWith(quoted.id);
    rerender(
      <SessionProvider>
        <ScenarioCard
          scenario={{
            ...SCENARIO,
            chosen_response_id: "first_to_pay",
            source_type: "client_answer",
          }}
          onSelectItem={onSelect}
        />
      </SessionProvider>,
    );
    expect(screen.getByText("Business rule: Stock is held at payment.")).toBeInTheDocument();
  });
});

describe("ImpactFlags", () => {
  it("explains answer conflicts and links the question", () => {
    const onQuestion = vi.fn();
    wrap(
      <ImpactFlags
        requirements={[req(quoted.id)]}
        conflicts={[
          {
            id: "CNF-002",
            item_ids: ["Q-001", quoted.id],
            description: `The answer to Q-001 ("In person") contradicts ${quoted.id}.`,
            resolved: false,
            resolution_decision_id: null,
          },
        ]}
        onSelect={() => {}}
        onSelectQuestion={onQuestion}
      />,
    );
    expect(screen.getByText(/Check the answer with the client/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Both can stand" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: /^Q-001/ }));
    expect(onQuestion).toHaveBeenCalledWith("Q-001");
  });
});
