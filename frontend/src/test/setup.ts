import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { MotionGlobalConfig } from "motion/react";
import { afterEach } from "vitest";

// Unit tests check content and behaviour, not movement: finish every animation at once.
MotionGlobalConfig.skipAnimations = true;

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  localStorage.clear();
});
