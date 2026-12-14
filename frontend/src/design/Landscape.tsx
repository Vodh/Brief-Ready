// Mountains and ocean waves from the approved design. Purely decorative: hidden from assistive
// technology, and still under prefers-reduced-motion (see design.css).

import type { CSSProperties } from "react";

import { PAGE_MOUNTAINS, PAGE_SEA } from "./shapes";
import type { ShapeLayer } from "./shapes";

const prefix = (cls: string) =>
  cls
    .split(/\s+/)
    .filter(Boolean)
    .map((c) => `br-${c}`)
    .join(" ");

function Layer({ layer }: { layer: ShapeLayer }) {
  return (
    <svg
      className={prefix(layer.cls)}
      width="200%"
      height={layer.height}
      viewBox={`0 0 2880 ${layer.height}`}
      preserveAspectRatio="none"
      style={{ display: "block" }}
    >
      {layer.paths.map((p, i) => (
        <path
          key={i}
          className={prefix(p.swell)}
          d={p.d}
          fill={p.fill}
          fillOpacity={p.opacity === 1 ? undefined : p.opacity}
        />
      ))}
    </svg>
  );
}

/** Layered mountains that rise from the bottom of their parent, then drift sideways. */
export function Mountains({ layers }: { layers: ShapeLayer[] }) {
  return (
    <>
      {layers.map((l, i) => (
        <div
          key={i}
          className="br-mtn"
          style={{ height: l.height, animationDelay: `${l.delay ?? 0}s` }}
        >
          <Layer layer={l} />
        </div>
      ))}
    </>
  );
}

/** A band of rolling, swelling waves. */
export function Sea({
  layers,
  height,
  className = "",
  style,
}: {
  layers: ShapeLayer[];
  height: number;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div aria-hidden="true" className={`br-sea ${className}`} style={{ height, ...style }}>
      {layers.map((l, i) => (
        <Layer key={i} layer={l} />
      ))}
    </div>
  );
}

/** The logo mark: three lines of a brief and a dot. */
export function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true" className="shrink-0">
      <rect width="28" height="28" rx="8" fill="#1D3557" />
      <path d="M8 9h8M8 14h12M8 19h6" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      <circle cx="20" cy="19" r="3" fill="#3D6F8E" />
    </svg>
  );
}

export function ArrowIcon({ size = 16 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

/** Status icon paths from the design (drawn inside a circle). */
const STATUS_PATH = {
  confirmed: "M8 12l3 3 5-6",
  unclear: "M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6M12 17h.01",
  missing: "M9 9l6 6M15 9l-6 6",
} as const;

export function StatusIcon({
  status,
  size = 14,
}: {
  status: keyof typeof STATUS_PATH;
  size?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <path d={STATUS_PATH[status]} />
    </svg>
  );
}

/** Backdrop shared by the workspace and the brief: pale peaks and rolling waves. */
export function PageBackdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 z-0">
      <div className="br-peaks absolute inset-x-0 top-[150px] h-[640px]">
        <Mountains layers={PAGE_MOUNTAINS} />
      </div>
      <Sea layers={PAGE_SEA} height={220} className="absolute! inset-x-0 bottom-0" />
    </div>
  );
}
