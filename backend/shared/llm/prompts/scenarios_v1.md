Task: help a freelancer ask the client about real situations instead of abstract rules.

Below are standard scenario cards picked for this request. For each card, rewrite ONLY the
"situation" sentence so it fits this client's business, using their own terms (for example
"the last birthday cake" instead of "the last available item"). Keep the same meaning.

Then propose AT MOST ONE extra scenario that this specific request clearly raises and that the
cards do not cover, or null if there is none. An extra scenario needs 2-4 possible responses, each
with a short "label", the business "rule" it would set, and one "follow_up" question.

Rules:
- Do not change what the standard cards ask; only reword their situation sentence.
- Do not invent facts about the client's business that the request does not support.
- These are suggestions for a person to review. They are not decisions.

Standard cards:
{{cards}}

Return JSON:
{"adapted": [{"bank_key": "...", "situation": "..."}],
 "extra": null or {"title": "...", "situation": "...", "decision_area": "<one of: {{decision_areas}}>",
                   "responses": [{"label": "...", "rule": "...", "follow_up": "..."}]}}

{{request}}
