// Shared motion presets, so every animation in the app moves the same way.
// <MotionConfig reducedMotion="user"> (App.tsx) turns movement off for people who ask their
// system for reduced motion: they still get fades, never slides or bounces.

import type { Transition, Variants } from "motion/react";

export const spring: Transition = { type: "spring", stiffness: 380, damping: 32, mass: 0.8 };
export const softSpring: Transition = { type: "spring", stiffness: 220, damping: 26 };
export const quick: Transition = { duration: 0.18, ease: [0.2, 0, 0, 1] };

/** Fade and rise: for content appearing on the page. */
export const rise: Variants = {
  hidden: { opacity: 0, y: 14 },
  show: { opacity: 1, y: 0, transition: softSpring },
};

/** A parent that reveals its children one after another. */
export const stagger = (gap = 0.06, delay = 0): Variants => ({
  hidden: {},
  show: { transition: { staggerChildren: gap, delayChildren: delay } },
});

/** Question cards slide in the direction of travel: forward from the right, back from the left. */
export const slide: Variants = {
  enter: (dir: number) => ({ opacity: 0, x: dir >= 0 ? 48 : -48, scale: 0.98 }),
  center: { opacity: 1, x: 0, scale: 1, transition: spring },
  exit: (dir: number) => ({
    opacity: 0,
    x: dir >= 0 ? -48 : 48,
    scale: 0.98,
    transition: quick,
  }),
};

/** Expand and collapse a panel's height smoothly. */
export const reveal: Variants = {
  closed: { opacity: 0, height: 0 },
  open: { opacity: 1, height: "auto", transition: softSpring },
};
