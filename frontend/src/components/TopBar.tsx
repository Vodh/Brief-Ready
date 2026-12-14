// The frosted header shared by every screen: logo (start over), an optional breadcrumb, the AI
// status, Help, and the screen's main action.

import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { api } from "../api/client";
import { BrandMark } from "../design/Landscape";
import type { Health } from "../types";
import { openHelp } from "./HelpSection";

function ProviderStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setDown(true));
  }, []);
  const pill =
    "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset";
  if (down)
    return (
      <span className={`${pill} bg-rose-50 text-rose-900 ring-rose-200`}>● Server offline</span>
    );
  if (!health) return null;
  if (!health.active_provider)
    return (
      <span className={`${pill} bg-rose-50 text-rose-900 ring-rose-200`}>● No AI configured</span>
    );
  if (health.fixture_mode)
    return (
      <span
        className={`${pill} bg-amber-50 text-amber-900 ring-amber-200`}
        title="Saved responses only"
      >
        <span>
          ● Demo<span className="hidden sm:inline"> mode</span>
        </span>
      </span>
    );
  return (
    <span
      className={`${pill} bg-emerald-50 text-emerald-900 ring-emerald-200`}
      title={health.active_provider}
    >
      ● AI ready
    </span>
  );
}

export function TopBar({
  onLogo,
  logoLabel,
  crumbs,
  nav,
  actions,
  wide = false,
  solid = false,
}: {
  onLogo: () => void;
  /** Read after "BriefReady" by screen readers, e.g. "(start over)". */
  logoLabel?: string;
  crumbs?: ReactNode;
  nav?: ReactNode;
  actions?: ReactNode;
  wide?: boolean;
  /** A little more opaque, for screens with busy backgrounds. */
  solid?: boolean;
}) {
  return (
    <header
      className={`sticky top-0 z-30 border-b border-slate-900/10 backdrop-blur-lg backdrop-saturate-150 ${solid ? "bg-white/85" : "bg-white/80"}`}
    >
      <div
        className={`mx-auto flex items-center justify-between gap-x-6 gap-y-3 px-4 py-2.5 sm:flex-wrap sm:px-8 sm:py-3 ${wide ? "max-w-[1760px] lg:px-10" : "max-w-[1200px]"}`}
      >
        <div className="flex min-w-0 items-center gap-3.5">
          <button
            type="button"
            onClick={onLogo}
            className="flex flex-none items-center gap-2.5 rounded-lg text-lg font-bold tracking-tight text-slate-900"
          >
            <BrandMark />
            {/* On phones the mark alone; the name stays for screen readers. */}
            <span className="sr-only sm:not-sr-only">BriefReady</span>
            {logoLabel && (
              <>
                {" "}
                <span className="sr-only">{logoLabel}</span>
              </>
            )}
          </button>
          {crumbs && <div className="hidden min-w-0 items-center gap-3.5 md:flex">{crumbs}</div>}
        </div>
        {nav && <div className="hidden md:block">{nav}</div>}
        <div className="flex flex-none items-center gap-1.5 sm:flex-wrap sm:gap-2.5">
          <ProviderStatus />
          <button
            type="button"
            onClick={openHelp}
            aria-label="Help"
            className="br-btn min-h-9 rounded-full px-2.5 py-1.5 text-sm font-semibold text-slate-900 ring-1 ring-slate-300 ring-inset hover:bg-white sm:px-3"
          >
            <span aria-hidden="true">❓</span>
            <span className="hidden sm:inline"> Help</span>
          </button>
          {actions}
        </div>
      </div>
    </header>
  );
}

/** "/" separator for breadcrumbs. */
export function Slash() {
  return (
    <span aria-hidden="true" className="text-[#9FBFCC]">
      /
    </span>
  );
}

/** The design's red pill button (primary action). */
export const RED_BUTTON =
  "br-btn br-sheen inline-flex min-h-11 items-center gap-2 rounded-full bg-brand-button px-4 py-2.5 text-sm font-semibold whitespace-nowrap text-white disabled:cursor-not-allowed disabled:opacity-60 sm:px-5";
