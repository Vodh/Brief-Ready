// "Tell us how BriefReady did": a link to the team's Google Form, near the bottom of the landing
// page. The server says where the form is (FEEDBACK_FORM_URL on /api/health); with no form set,
// the section is not shown at all, so the page never offers a link that goes nowhere.

import { useEffect, useState } from "react";

import { api } from "../api/client";
import { isGoogleForm } from "../lib/feedback";
import { RED_BUTTON } from "./TopBar";

export function FeedbackSection() {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api
      .health()
      .then((h) => live && setUrl(isGoogleForm(h.feedback_url) ? h.feedback_url : null))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);
  if (!url) return null;

  return (
    <section
      id="feedback"
      aria-labelledby="feedback-title"
      className="scroll-mt-20 bg-brand-navy px-5 pt-6 pb-2 sm:px-8"
    >
      <div className="mx-auto flex max-w-[1200px] flex-col gap-6 rounded-[26px] bg-brand-honeydew px-6 py-8 sm:px-10 md:flex-row md:items-center md:justify-between">
        <div className="flex max-w-[680px] flex-col gap-2.5">
          <p className="m-0 font-mono text-[13px] font-medium tracking-[0.12em] text-brand-muted uppercase">
            Feedback
          </p>
          <h2
            id="feedback-title"
            className="m-0 text-[clamp(24px,3.2vw,32px)] leading-tight font-bold tracking-[-0.02em] text-slate-900"
          >
            Tell us how BriefReady did
          </h2>
          <p className="m-0 text-[16px] leading-normal text-[#2F5A75]">
            Did it catch what mattered? Was anything confusing or broken? Your answers help us
            decide what to fix next.
          </p>
          <p className="m-0 text-sm leading-normal text-brand-muted">
            Opens a short Google Form in a new tab.
          </p>
        </div>
        <a
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className={`${RED_BUTTON} self-start no-underline md:self-center`}
        >
          Give feedback <span aria-hidden="true">↗</span>
          <span className="sr-only"> (opens Google Forms in a new tab)</span>
        </a>
      </div>
    </section>
  );
}
