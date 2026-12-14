Task: break the client's project request into atomic requirements, and list important decisions it leaves open.

An atomic requirement states ONE thing (one feature, one deliverable, one date, one constraint, one responsibility).
Split sentences that contain several requirements.

For each item return:
- "text": the requirement in plain words (one short sentence). Do not add details the request does not give.
- "quote": the shortest exact substring of the request that supports the item, copied character for character.
  Use null ONLY for missing items.
- "start" / "end": character offsets of the quote in the request if you can, otherwise null. They are re-checked in code.
- "category": one of: {{categories}}
- "proposed_status":
  - "confirmed": stated explicitly, specifically, firmly and without conflict (e.g. "Delivery by 3 March").
  - "unclear": mentioned, but vague, hedged, ambiguous, or conflicting (e.g. "a modern look", "maybe a blog", "soon").
  - "missing": an important decision the request does not address at all. Missing items have quote = null.
- "decision_area": one of these keys:
{{decision_areas}}
- "open_detail": for unclear or missing items, a few words on what still has to be decided; otherwise null.

Rules:
- Never invent requirements, numbers, dates, features or names that the request does not state.
- When unsure between confirmed and unclear, choose unclear.
- Only list a missing item when that decision clearly matters for this specific request (for example, how customers pay
  when the request mentions online orders). Do not list generic gaps for every area; that is checked separately.

Return JSON: {"requirements": [ ... ]}

The request:
{{request}}
