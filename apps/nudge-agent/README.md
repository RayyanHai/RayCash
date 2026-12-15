# Weekly Nudge Agent

Azure Functions timer-triggered agent that generates personalized weekly
financial nudges grounded in computed budget/goal data.

## Setup
1. Install Azure Functions Core Tools
2. pip install -r requirements.txt
3. Configure env vars: LLM_PROVIDER, ANTHROPIC_API_KEY (or AZURE_FOUNDRY_*)
4. func start

## Evals
Each run logs: user_id, numbers_snapshot (what the model saw), nudge_text, timestamp.
Compare nudge predictions against actual month-end outcomes to measure accuracy.
