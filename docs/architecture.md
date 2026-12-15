# Architecture

> This document captures the system design — data model, request flows, sync strategy, and the agent loop.

## Overview

[TODO — high-level diagram and one-paragraph summary of how the pieces fit together.]

## Data model

[TODO — fill in once schema is finalized. Should cover: users, plaid_items, accounts, transactions, recurring_groups, categories, budgets, forecasts, agent_conversations, agent_messages, audit_log.]

## Request flows

### Linking a bank account

[TODO — sequence diagram or numbered steps for the Plaid Link flow.]

### Transaction sync

[TODO — webhook path + periodic sync path, how they interact, cursor management.]

### Agent chat turn

[TODO — message arrives, agent loop runs, tool calls execute, response streams back.]

## Sync strategy

[TODO — `/transactions/sync` cursor handling, webhook handling, idempotency.]

## The agent loop

[TODO — tool definitions, system prompt structure, how tool results are folded back in, max-turn limits.]
