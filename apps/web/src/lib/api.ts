/**
 * RayCash API client — talks to the FastAPI backend.
 *
 * Backend shapes (snake_case) live here. The UI works in the design's
 * camelCase types (src/types.ts); src/lib/adapters.ts maps between them.
 */

import { demoAgentChat, demoRequest } from "./demo";

export const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/**
 * Demo mode serves sample data from the browser (src/lib/demo.ts) instead of
 * calling the backend. It is on when VITE_DEMO_MODE=true, or for any
 * production build that was not given a VITE_API_URL (e.g. a Vercel preview).
 */
export const DEMO_MODE =
  import.meta.env.VITE_DEMO_MODE === "true" || (import.meta.env.PROD && !import.meta.env.VITE_API_URL);

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (DEMO_MODE) {
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
    return demoRequest<T>(init?.method ?? "GET", path, body);
  }
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    const body = await res.text().catch(() => res.statusText);
    throw new Error(`${init?.method ?? "GET"} ${path} → ${res.status}: ${body}`);
  }
  // 204 / empty body guard
  const text = await res.text();
  return (text ? JSON.parse(text) : null) as T;
}

const jsonInit = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// ---------------------------------------------------------------------------
// Backend response shapes
// ---------------------------------------------------------------------------

export interface BUser {
  id: string;
  email: string;
  display_name: string | null;
}

export interface BItem {
  id: string;
  user_id: string;
  plaid_item_id: string;
  institution_id: string | null;
  institution_name: string | null;
}

export interface BTransaction {
  id: string;
  user_id: string;
  item_id: string | null;
  plaid_transaction_id: string;
  /** Signed: negative = spend, positive = income. */
  amount: number;
  merchant_name: string | null;
  category: string | null;
  /** YYYY-MM-DD */
  date: string;
  posted: boolean;
}

export interface BBudgetStatus {
  budget_id: string;
  category: string;
  limit: number;
  spent: number;
  remaining: number;
  pct_used: number;
  projected_end_of_period: number;
  status: "under" | "warning" | "over";
}

export interface BBudget {
  id: string;
  user_id: string;
  category: string;
  limit_amount: number;
  period: string;
  active: boolean;
}

export interface BForecast {
  period: string;
  numbers: Record<string, unknown>;
  narrative: string;
  risk_flags: string[];
}

export interface BGoalStatus {
  goal_id: string;
  name: string;
  target: number;
  saved: number;
  remaining: number;
  pct: number;
  deadline: string | null;
  weeks_left: number | null;
  required_weekly: number | null;
  on_track: boolean;
}

export interface BRecurringCandidate {
  merchant: string;
  typical_amount: number;
  cadence_days: number;
  confidence: number;
  sample_count: number;
}

// ---------------------------------------------------------------------------
// Users / identity
// ---------------------------------------------------------------------------

export function createOrGetUser(email: string, displayName?: string): Promise<BUser> {
  return request<BUser>("/users", jsonInit("POST", { email, display_name: displayName ?? null }));
}

// ---------------------------------------------------------------------------
// Plaid
// ---------------------------------------------------------------------------

export function getItems(userId: string): Promise<BItem[]> {
  return request<BItem[]>(`/plaid/items?user_id=${userId}`);
}

export function getMockPublicToken(): Promise<string> {
  return request<{ public_token: string }>("/plaid/sandbox/public-token", jsonInit("POST", {})).then(
    (d) => d.public_token,
  );
}

export function exchangePublicToken(publicToken: string, userId: string): Promise<BItem> {
  return request<BItem>("/plaid/items", jsonInit("POST", { public_token: publicToken, user_id: userId }));
}

export function syncItem(
  itemId: string,
  userId: string,
): Promise<{ transactions_synced: number; new_cursor: string }> {
  return request(`/plaid/items/${itemId}/sync?user_id=${userId}`, { method: "POST" });
}

/** Connect the mock sandbox bank end-to-end and sync its transactions. */
export async function connectMockBankAndSync(userId: string): Promise<{ item: BItem; synced: number }> {
  const publicToken = await getMockPublicToken();
  const item = await exchangePublicToken(publicToken, userId);
  const { transactions_synced } = await syncItem(item.id, userId);
  return { item, synced: transactions_synced };
}

// ---------------------------------------------------------------------------
// Transactions
// ---------------------------------------------------------------------------

export function getTransactions(userId: string): Promise<BTransaction[]> {
  return request<BTransaction[]>(`/transactions?user_id=${userId}`);
}

export interface ManualTransactionInput {
  amount: number; // signed: negative = expense, positive = income
  merchant_name: string | null;
  category: string | null;
  date: string; // YYYY-MM-DD
  posted: boolean;
}

export function createManualTransaction(
  userId: string,
  data: ManualTransactionInput,
): Promise<BTransaction> {
  return request<BTransaction>(`/transactions?user_id=${userId}`, jsonInit("POST", data));
}

export function deleteTransaction(transactionId: string, userId: string): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>(`/transactions/${transactionId}?user_id=${userId}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Budgets
// ---------------------------------------------------------------------------

export function getBudgetStatuses(userId: string): Promise<BBudgetStatus[]> {
  return request<BBudgetStatus[]>(`/budgets?user_id=${userId}`);
}

export function createBudget(
  userId: string,
  data: { category: string; limit_amount: number; period?: string },
): Promise<BBudget> {
  return request<BBudget>(`/budgets?user_id=${userId}`, jsonInit("POST", data));
}

export function updateBudget(
  budgetId: string,
  userId: string,
  data: { limit_amount?: number; period?: string; active?: boolean },
): Promise<BBudget> {
  return request<BBudget>(`/budgets/${budgetId}?user_id=${userId}`, jsonInit("PATCH", data));
}

// ---------------------------------------------------------------------------
// Reports / insights
// ---------------------------------------------------------------------------

export function getForecast(userId: string): Promise<BForecast> {
  return request<BForecast>(`/insights/forecast?user_id=${userId}`);
}

export function getGoalStatuses(userId: string): Promise<BGoalStatus[]> {
  return request<BGoalStatus[]>(`/goals?user_id=${userId}`);
}

export function getRecurringInsights(userId: string): Promise<BRecurringCandidate[]> {
  return request<BRecurringCandidate[]>(`/insights/recurring?user_id=${userId}`);
}

// ---------------------------------------------------------------------------
// Agent chat (SSE stream)
// ---------------------------------------------------------------------------

export interface AgentHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export type AgentEvent =
  | { type: "tool_call"; name: string }
  | { type: "text"; delta: string }
  | { type: "done" }
  | { type: "error"; message: string };

/**
 * Stream an agent response. Calls `onEvent` for each SSE event
 * (tool_call / text / done / error). Resolves when the stream ends.
 */
export async function streamAgentChat(
  userId: string,
  message: string,
  history: AgentHistoryMessage[],
  onEvent: (ev: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  if (DEMO_MODE) return demoAgentChat(message, history, onEvent, signal);
  const res = await fetch(`${API_BASE}/agent/chat`, {
    ...jsonInit("POST", { user_id: userId, message, history }),
    signal,
  });
  if (!res.ok || !res.body) {
    const body = await res.text().catch(() => res.statusText);
    throw new Error(`POST /agent/chat → ${res.status}: ${body}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // SSE frames are separated by a blank line.
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      for (const line of frame.split("\n")) {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) continue;
        const json = trimmed.slice(5).trim();
        if (!json) continue;
        try {
          onEvent(JSON.parse(json) as AgentEvent);
        } catch {
          /* ignore malformed frame */
        }
      }
    }
  }
}
