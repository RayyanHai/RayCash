# The Agent

> This document captures the design of the AI agent — its tools, system prompt, and the loop that ties them together.

## Tools

[TODO — list each tool with its name, parameters, return shape, and why it exists.]

Sketch of the planned tool set:

- `get_transactions(start_date, end_date, category?, merchant?)` — query the transaction log.
- `get_recurring_charges()` — return detected recurring patterns with cadence and average amount.
- `forecast_cashflow(days_ahead)` — project balance forward based on recurring patterns and trend.
- `compare_to_previous_period(period)` — compare current spending to prior week/month.
- `get_balance_trajectory()` — return the actual balance curve over a window.

## System prompt

[TODO — final version goes here.]

## The loop

[TODO — describe the loop: model call → tool dispatch → result feed-back → terminate. Include max-iteration safety.]

## Logging and audit

[TODO — every tool call and its result is logged. Document the schema.]

## Example interactions

[TODO — paste 2-3 real conversations once the agent is working. These double as demo material.]
