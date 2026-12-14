// Reading extra fields from the brief endpoint's loose JSON data.

export interface TypoHint {
  question_id: string;
  word: string;
  suggestion: string;
}

/** Possible typos the server found in typed answers. Read defensively: brief data is loose JSON. */
export function typoHints(data: Record<string, unknown> | undefined): TypoHint[] {
  const raw = data?.["typo_hints"];
  if (!Array.isArray(raw)) return [];
  return raw.filter(
    (h): h is TypoHint =>
      typeof h === "object" &&
      h !== null &&
      typeof (h as TypoHint).question_id === "string" &&
      typeof (h as TypoHint).word === "string" &&
      typeof (h as TypoHint).suggestion === "string",
  );
}
