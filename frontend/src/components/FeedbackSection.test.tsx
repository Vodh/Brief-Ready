import { render, screen } from "@testing-library/react";

import { isGoogleForm } from "../lib/feedback";
import { FeedbackSection } from "./FeedbackSection";

function health(feedback_url: string | null | undefined) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            status: "ok",
            llm_provider_order: ["fixture"],
            configured_providers: ["fixture"],
            active_provider: "fixture",
            fixture_mode: true,
            ...(feedback_url === undefined ? {} : { feedback_url }),
          }),
          { status: 200 },
        ),
    ),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("FeedbackSection", () => {
  it("links to the team's Google Form in a new tab", async () => {
    health("https://forms.gle/abc123");
    render(<FeedbackSection />);
    const link = await screen.findByRole("link", { name: /Give feedback/ });
    expect(link).toHaveAttribute("href", "https://forms.gle/abc123");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveAccessibleName(/opens Google Forms in a new tab/);
    expect(screen.getByRole("region", { name: "Tell us how BriefReady did" })).toBeInTheDocument();
  });

  it.each([null, undefined, "https://evil.example/forms/x"])(
    "is not shown when no Google Form is set (%s)",
    async (url) => {
      health(url);
      render(<FeedbackSection />);
      await new Promise((r) => setTimeout(r, 20));
      expect(screen.queryByRole("link", { name: /Give feedback/ })).not.toBeInTheDocument();
    },
  );

  it("accepts only https Google Forms addresses", () => {
    expect(isGoogleForm("https://forms.gle/abc")).toBe(true);
    expect(isGoogleForm("https://docs.google.com/forms/d/e/x/viewform")).toBe(true);
    expect(isGoogleForm("http://forms.gle/abc")).toBe(false);
    expect(isGoogleForm("https://forms.gle/")).toBe(false);
    expect(isGoogleForm("https://docs.google.com/document/d/1")).toBe(false);
    expect(isGoogleForm("https://forms.gle.evil.example/a")).toBe(false);
    expect(isGoogleForm("javascript:alert(1)")).toBe(false);
    expect(isGoogleForm("not a url")).toBe(false);
  });
});
