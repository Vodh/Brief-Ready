// Small shared UI pieces. Every status is shown as text plus an icon, never colour alone.

import { useEffect, useId, useRef, useState } from "react";
import type { ComponentPropsWithRef, ReactNode } from "react";

import { STATUS_ICON, STATUS_LABEL, STATUS_STYLE } from "../lib/labels";
import type { Status } from "../types";

export function StatusBadge({ status }: { status: Status }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ring-1 ring-inset ${STATUS_STYLE[status]}`}
    >
      <span aria-hidden="true">{STATUS_ICON[status]}</span>
      {STATUS_LABEL[status]}
    </span>
  );
}

const CHIP_TONES = {
  slate: "bg-slate-100 text-slate-700",
  amber: "bg-amber-100 text-amber-900",
  rose: "bg-rose-100 text-rose-900",
  sky: "bg-sky-100 text-sky-900",
  emerald: "bg-emerald-100 text-emerald-900",
  violet: "bg-violet-100 text-violet-900",
};

export function Chip({
  children,
  tone = "slate",
}: {
  children: ReactNode;
  tone?: keyof typeof CHIP_TONES;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-semibold ${CHIP_TONES[tone]}`}
    >
      {children}
    </span>
  );
}

type Variant = "primary" | "dark" | "secondary" | "danger" | "ghost" | "success";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-violet-700 text-white shadow-sm hover:bg-violet-800 disabled:bg-slate-300 disabled:text-slate-600 disabled:shadow-none",
  dark: "bg-slate-900 text-white shadow-sm hover:bg-slate-700 disabled:bg-slate-300 disabled:text-slate-600",
  secondary:
    "bg-white text-slate-900 ring-1 ring-inset ring-slate-300 hover:bg-slate-50 disabled:text-slate-500",
  danger:
    "bg-white text-rose-800 ring-1 ring-inset ring-rose-300 hover:bg-rose-50 disabled:text-slate-500",
  ghost: "text-slate-700 hover:bg-slate-100 hover:text-slate-900 disabled:text-slate-500",
  success:
    "bg-emerald-700 text-white shadow-sm hover:bg-emerald-800 disabled:bg-slate-300 disabled:text-slate-600",
};

const SIZES = {
  sm: "px-2.5 py-1 text-xs",
  md: "px-3.5 py-2 text-sm",
  lg: "px-5 py-3 text-base",
};

export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  ...props
}: ComponentPropsWithRef<"button"> & { variant?: Variant; size?: keyof typeof SIZES }) {
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-1.5 rounded-xl font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-600 disabled:cursor-not-allowed ${VARIANTS[variant]} ${SIZES[size]} ${className}`}
      {...props}
    />
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-2xl bg-white shadow-sm ring-1 ring-slate-200 ${className}`}>
      {children}
    </div>
  );
}

/** A small "More" menu: rarely needed actions stay out of the way until asked for. */
export function MoreMenu({
  label,
  items,
  disabled = false,
}: {
  label: string;
  items: { label: string; onSelect: () => void; danger?: boolean; hidden?: boolean }[];
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  const shown = items.filter((i) => !i.hidden);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (
        e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)
      )
        setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (shown.length === 0) return null;
  return (
    <div ref={ref} className="relative">
      <Button
        size="sm"
        variant="ghost"
        aria-expanded={open}
        aria-controls={id}
        aria-label={label}
        disabled={disabled}
        onClick={() => setOpen(!open)}
      >
        More <span aria-hidden="true">▾</span>
      </Button>
      {open && (
        <ul
          id={id}
          className="absolute right-0 z-20 mt-1 min-w-44 rounded-xl bg-white p-1 shadow-lg ring-1 ring-slate-200"
        >
          {shown.map((item) => (
            <li key={item.label}>
              <button
                type="button"
                className={`w-full rounded-lg px-3 py-2 text-left text-sm font-medium hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-violet-600 ${item.danger ? "text-rose-800" : "text-slate-800"}`}
                onClick={() => {
                  setOpen(false);
                  item.onSelect();
                }}
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
