# README.WIP.md — scratchpad, not for public consumption

This is where I dump messy notes during development. The polished README is what ships; this is where ideas, half-thoughts, and TODOs live until they're ready.

Delete this file before going public.

---

## Open questions
- [ ] Project name (current placeholder: `[PROJECT_NAME]`)
- [ ] Will the agent be available in the dashboard sidebar or a dedicated /chat page? Both?
- [ ] How aggressive should alerts be? Hourly? Daily digest?
- [ ] Multi-account support — important for the demo, or skip?

## Stories I want to be able to tell in interviews
- "I treated this as a real fintech tool from day one, which meant the security work came before the feature work."
- "I gave Claude a set of tools and let it figure out which ones to call. The non-obvious work was in the tool design — making each tool focused enough that the agent didn't get lost."
- "I tracked my own forecast accuracy over time so I could see whether the model was actually useful or just confident."
- [add more as you go]

## Screenshots needed
- [ ] Hero shot — dashboard + agent panel open
- [ ] Architecture diagram (Excalidraw)
- [ ] Agent demo — a real conversation with tool calls visible
- [ ] Mobile view (if responsive holds up)
- [ ] Forecast accuracy chart

## Loom script (rough)
- 0:00–0:20 — Hook + one-sentence pitch + dashboard reveal
- 0:20–1:00 — Agent demo: ask "will I make it to the end of the month?"
- 1:00–1:30 — Architecture flash + repo link

## Blog post ideas (in dev log order)
1. Why I'm building this (project intro, problem framing)
2. The security setup — what I did before writing a feature
3. Plaid integration walkthrough — link flow + webhooks
4. Auto-categorization: Plaid + LLM correction
5. The agent: tool design and the loop
6. Forecasting cash flow on irregular income
7. Retrospective — what I'd do differently

## Things to remove from this file before going public
- This entire file (delete it)
- Any TODO comments embedded in README.md
- Any commented-out hero images that don't exist yet
- Any links pointing to `#`
