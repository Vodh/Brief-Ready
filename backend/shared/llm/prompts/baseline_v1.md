Read the client's project request and list its requirements.

For each requirement give:
- "text": the requirement in plain words
- "quote": the exact words from the request that support it, or null if there are none
- "status": "confirmed" if the request clearly states it, "unclear" if it is vague or uncertain,
  or "missing" if it is something the project needs that the request does not mention

Return JSON: {"requirements": [{"text": "...", "quote": "..." or null, "status": "confirmed" | "unclear" | "missing"}]}

{{request}}
