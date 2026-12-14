# Prompt change log

Prompts live in `backend/shared/llm/prompts/*.md`. Bump the version (`_v2`) for every change and log it here.

| Date | File | Change | Why |
|---|---|---|---|
| 2026-12-06 | `*_v1.md` | Placeholders created (no prompt content yet) | Phase 0 scaffold |
| 2026-12-06 | `system_v1.md` | Shared system prompt: request is untrusted data between delimiters, no invention, exact quotes, JSON only | Rules 2 and 8 |
| 2026-12-06 | `schema_retry_v1.md` | Retry note with the validation error | Rule 9 |
| 2026-12-06 | `json_instruction_v1.md` | Puts the JSON schema in the system prompt for Groq JSON mode | Groq JSON mode doesn't enforce shape |
| 2026-12-06 | `extract_v1.md` | First version: atomic requirements, exact quotes, status rules, decision areas | E01 |
| 2026-12-06 | `quote_retry_v1.md` | First version: re-quote exactly or drop unverified items | E02 retry (rule: retry once) |
| 2026-12-06 | `baseline_v1.md` | Plain single-prompt baseline (text, quote, status), used only by `eval/run_eval.py` | A baseline is needed for comparison |
| 2026-12-06 | `questions_v1.md` | First version: plain-language questions, decision keys with prerequisites, I/R/E scoring | E03 |
| 2026-12-06 | `interpretations_v1.md` | First version: 2–3 clearly different readings of one quoted item, with consequences and one follow-up; no new facts | E05 |
| 2026-12-06 | `scenarios_v1.md` | First version: reword only the bank cards' situation; propose at most one extra scenario | E06 |
| 2026-12-06 | `interpretations_v2.md` | The item (id, text, quote, what is unclear) is now JSON inside the untrusted-data delimiters | Rule 8: quotes come from the pasted request |
| 2026-12-06 | `questions_v2.md` | Open items JSON is now inside the untrusted-data delimiters | Rule 8 |
| 2026-12-07 | `questions_v3.md` | Beginner-friendly questions (no jargon, ≤ 20 words, prefer choices or yes/no, 2–4 options); adds `explanation` (why it matters, ≤ 40 words) and `suggested_answer` (simplest safe default, or null) | User feedback: questions were too vague for non-experts; unanswered questions need a suggestion that helps beginners decide |
| 2026-12-08 | `questions_v4.md` | Options name who acts ("The client provides them"), never "I/we/you"; no input-format hints like "(YYYY-MM-DD)" in question text | Brief review: first-person options read ambiguously in a brief, and format hints showed up as raw text |
| 2026-12-12 | `questions_v5.md` | Options must be distinct, concrete and ordered; adds `option_notes` (one trade-off line per option) and `suggestion_quote` (exact request words a suggestion is based on); null suggestions for personal facts and for dates, money or counts the request doesn't hint at | User asked for better suggestions: grounded in the request, showing the trade-off, fewer bad ones |
| 2026-12-13 | `questions_v6.md` | Money is always in Indian rupees (₹) with Indian digit grouping; never dollars or another currency | User asked for rupees as the standard unit for budget questions |
| 2026-12-12 | `followup_v1.md` | First version: reword one code-built easier follow-up (same type, same number of options, ≤ 25 words); the client's answer is untrusted data | Follow-up loop: code decides, AI only rewords |
