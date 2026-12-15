/**
 * Demo mode: an in-browser stand-in for the FastAPI backend.
 *
 * When the app is deployed without a backend (e.g. a Vercel preview), every
 * call in api.ts is routed here instead of over the network. It serves a
 * synthetic college-student persona (paychecks, rent, subscriptions, food)
 * and mirrors the backend's response shapes and finance rules, so the UI
 * code is identical in both modes. Writes are kept in localStorage.
 *
 * The "Ray" agent here is scripted: it emits the same tool_call / text
 * events as the real Claude agent, but picks tools by keyword and builds
 * its answer from the demo data. The real agent lives in apps/api.
 */

import type {
  AgentEvent,
  AgentHistoryMessage,
  BBudget,
  BBudgetStatus,
  BGoalStatus,
  BItem,
  BRecurringCandidate,
  BTransaction,
  BUser,
} from "./api";

const STORE_KEY = "raycash_demo_state_v1";
const USER_ID = "00000000-0000-4000-8000-000000000001";
const ITEM_ID = "00000000-0000-4000-8000-0000000000a1";

interface DemoState {
  transactions: BTransaction[];
  budgets: BBudget[];
}

// ---------------------------------------------------------------------------
// Synthetic data
// ---------------------------------------------------------------------------

/** Small seeded PRNG so the demo data is the same on every load. */
function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const iso = (d: Date) => d.toISOString().slice(0, 10);
const round2 = (n: number) => Math.round(n * 100) / 100;

function generateTransactions(): BTransaction[] {
  const rand = mulberry32(42);
  const pick = <T,>(xs: T[]) => xs[Math.floor(rand() * xs.length)];
  const between = (lo: number, hi: number) => round2(lo + rand() * (hi - lo));
  const today = new Date();
  today.setUTCHours(12, 0, 0, 0);

  const txns: BTransaction[] = [];
  let n = 0;
  const add = (date: Date, amount: number, merchant: string, category: string) => {
    if (date > today) return;
    n += 1;
    txns.push({
      id: `demo-txn-${n}`,
      user_id: USER_ID,
      item_id: ITEM_ID,
      plaid_transaction_id: `demo-${n}`,
      amount: round2(amount),
      merchant_name: merchant,
      category,
      date: iso(date),
      posted: true,
    });
  };

  for (let back = 120; back >= 0; back--) {
    const d = new Date(today);
    d.setUTCDate(today.getUTCDate() - back);
    const dom = d.getUTCDate();
    const dow = d.getUTCDay();

    // Income: biweekly campus job + monthly family support
    if (back % 14 === 3) add(d, between(560, 640), "Campus Library Payroll", "Income");
    if (dom === 1) add(d, 750, "Family Transfer", "Income");

    // Fixed monthly bills and subscriptions
    if (dom === 1) add(d, -850, "Maple Street Apartments", "Rent");
    if (dom === 4) add(d, -11.99, "Spotify", "Subscriptions");
    if (dom === 9) add(d, -15.49, "Netflix", "Subscriptions");
    if (dom === 15) add(d, -10, "GitHub", "Subscriptions");
    if (dom === 20) add(d, -45, "Mint Mobile", "Utilities");

    // Variable spending
    if (dow === 0 || rand() < 0.12) add(d, -between(35, 95), pick(["H-E-B", "Trader Joe's", "Target"]), "Groceries");
    if (rand() < 0.45) add(d, -between(4.5, 8.5), pick(["Starbucks", "Bennu Coffee", "Dutch Bros"]), "Coffee");
    if (rand() < 0.3) add(d, -between(9, 28), pick(["Chipotle", "Torchy's Tacos", "Raising Cane's", "DoorDash"]), "Dining");
    if (rand() < 0.12) add(d, -between(8, 24), pick(["Uber", "Lyft", "CapMetro"]), "Transport");
    if (rand() < 0.06) add(d, -between(12, 70), pick(["Amazon", "Campus Bookstore", "Best Buy"]), "Shopping");
    if (rand() < 0.04) add(d, -between(15, 40), pick(["AMC Theatres", "Steam", "Topgolf"]), "Entertainment");
  }
  return txns.sort((a, b) => b.date.localeCompare(a.date));
}

function defaultBudgets(): BBudget[] {
  const limits: Array<[string, number]> = [
    ["Groceries", 320],
    ["Dining", 180],
    ["Coffee", 90],
    ["Transport", 80],
    ["Entertainment", 60],
  ];
  return limits.map(([category, limit_amount], i) => ({
    id: `demo-budget-${i + 1}`,
    user_id: USER_ID,
    category,
    limit_amount,
    period: "monthly",
    active: true,
  }));
}

let cache: DemoState | null = null;

function state(): DemoState {
  if (cache) return cache;
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) return (cache = JSON.parse(raw) as DemoState);
  } catch {
    /* fall through to a fresh dataset */
  }
  cache = { transactions: generateTransactions(), budgets: defaultBudgets() };
  save();
  return cache;
}

function save() {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(cache));
  } catch {
    /* storage full or disabled: keep in memory only */
  }
}

export function resetDemoData() {
  localStorage.removeItem(STORE_KEY);
  cache = null;
}

// ---------------------------------------------------------------------------
// Finance rules (mirrors apps/api/app/services/finance_engine.py)
// ---------------------------------------------------------------------------

function monthWindow() {
  const today = new Date();
  const start = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), 1));
  const daysInMonth = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth() + 1, 0)).getUTCDate();
  const daysElapsed = today.getUTCDate();
  return { start: iso(start), end: iso(today), daysInMonth, daysElapsed };
}

function budgetStatuses(): BBudgetStatus[] {
  const { start, end, daysInMonth, daysElapsed } = monthWindow();
  return state()
    .budgets.filter((b) => b.active)
    .map((b) => {
      const spent = round2(
        state()
          .transactions.filter((t) => t.category === b.category && t.date >= start && t.date <= end && t.amount < 0)
          .reduce((s, t) => s - t.amount, 0),
      );
      const projected = round2((spent / Math.max(1, daysElapsed)) * daysInMonth);
      const status: BBudgetStatus["status"] =
        projected > b.limit_amount ? "over" : projected >= b.limit_amount * 0.8 ? "warning" : "under";
      return {
        budget_id: b.id,
        category: b.category,
        limit: b.limit_amount,
        spent,
        remaining: round2(b.limit_amount - spent),
        pct_used: b.limit_amount ? round2((spent / b.limit_amount) * 100) : 0,
        projected_end_of_period: projected,
        status,
      };
    });
}

function goalStatuses(): BGoalStatus[] {
  const goals = [
    { id: "demo-goal-1", name: "Emergency fund", target: 2000, saved: 1240, weeksOut: 20 },
    { id: "demo-goal-2", name: "New laptop", target: 1400, saved: 380, weeksOut: 16 },
  ];
  return goals.map((g) => {
    const deadline = new Date();
    deadline.setUTCDate(deadline.getUTCDate() + g.weeksOut * 7);
    const remaining = g.target - g.saved;
    const required = round2(remaining / g.weeksOut);
    return {
      goal_id: g.id,
      name: g.name,
      target: g.target,
      saved: g.saved,
      remaining,
      pct: round2((g.saved / g.target) * 100),
      deadline: iso(deadline),
      weeks_left: g.weeksOut,
      required_weekly: required,
      on_track: required <= 75,
    };
  });
}

function recurringCharges(): BRecurringCandidate[] {
  const byMerchant = new Map<string, BTransaction[]>();
  for (const t of state().transactions) {
    if (t.amount >= 0 || !t.merchant_name) continue;
    const list = byMerchant.get(t.merchant_name) ?? [];
    list.push(t);
    byMerchant.set(t.merchant_name, list);
  }
  const out: BRecurringCandidate[] = [];
  for (const [merchant, list] of byMerchant) {
    if (list.length < 3) continue;
    const amounts = list.map((t) => -t.amount);
    const avg = amounts.reduce((a, b) => a + b, 0) / amounts.length;
    const spread = Math.max(...amounts) - Math.min(...amounts);
    if (spread > avg * 0.05) continue; // recurring charges have a stable amount
    const dates = list.map((t) => new Date(t.date).getTime()).sort((a, b) => a - b);
    const gaps = dates.slice(1).map((d, i) => (d - dates[i]) / 86_400_000);
    const cadence = Math.round(gaps.reduce((a, b) => a + b, 0) / gaps.length);
    out.push({ merchant, typical_amount: round2(avg), cadence_days: cadence, confidence: 0.95, sample_count: list.length });
  }
  return out.sort((a, b) => b.typical_amount - a.typical_amount);
}

// ---------------------------------------------------------------------------
// Request router (same paths as the FastAPI app)
// ---------------------------------------------------------------------------

const DEMO_USER: BUser = { id: USER_ID, email: "demo@raycash.app", display_name: "Demo Student" };
const DEMO_ITEM: BItem = {
  id: ITEM_ID,
  user_id: USER_ID,
  plaid_item_id: "demo-item-4821",
  institution_id: "ins_demo",
  institution_name: "Demo Credit Union",
};

export async function demoRequest<T>(method: string, path: string, body?: unknown): Promise<T> {
  await new Promise((r) => setTimeout(r, 120)); // feel like a network call
  const { pathname } = new URL(path, "http://demo");
  const s = state();
  const route = `${method} ${pathname}`;

  if (route === "POST /users") return DEMO_USER as T;
  if (route === "GET /plaid/items") return [DEMO_ITEM] as T;
  if (route === "POST /plaid/sandbox/public-token") return { public_token: "demo-public-token" } as T;
  if (route === "POST /plaid/items") return DEMO_ITEM as T;
  if (/^POST \/plaid\/items\/[^/]+\/sync$/.test(route)) return { transactions_synced: 0, new_cursor: "demo" } as T;

  if (route === "GET /transactions") return s.transactions as T;
  if (route === "POST /transactions") {
    const input = body as Omit<BTransaction, "id" | "user_id" | "item_id" | "plaid_transaction_id">;
    const id = `demo-manual-${Date.now()}`;
    const txn: BTransaction = { ...input, id, user_id: USER_ID, item_id: null, plaid_transaction_id: id };
    s.transactions = [txn, ...s.transactions].sort((a, b) => b.date.localeCompare(a.date));
    save();
    return txn as T;
  }
  const del = pathname.match(/^\/transactions\/(.+)$/);
  if (method === "DELETE" && del) {
    s.transactions = s.transactions.filter((t) => t.id !== del[1]);
    save();
    return { ok: true } as T;
  }

  if (route === "GET /budgets") return budgetStatuses() as T;
  if (route === "POST /budgets") {
    const input = body as { category: string; limit_amount: number; period?: string };
    const b: BBudget = {
      id: `demo-budget-${Date.now()}`,
      user_id: USER_ID,
      category: input.category,
      limit_amount: input.limit_amount,
      period: input.period ?? "monthly",
      active: true,
    };
    s.budgets.push(b);
    save();
    return b as T;
  }
  const patch = pathname.match(/^\/budgets\/(.+)$/);
  if (method === "PATCH" && patch) {
    const b = s.budgets.find((x) => x.id === patch[1]);
    if (!b) throw new Error(`PATCH ${pathname} → 404: budget not found`);
    Object.assign(b, body);
    save();
    return b as T;
  }

  if (route === "GET /goals") return goalStatuses() as T;
  if (route === "GET /insights/recurring") return recurringCharges() as T;

  throw new Error(`${method} ${pathname} → 404: not available in demo mode`);
}

// ---------------------------------------------------------------------------
// Scripted "Ray" agent
// ---------------------------------------------------------------------------

const money = (n: number) => `$${n.toFixed(2)}`;

function spendByCategory(sinceIso: string) {
  const totals = new Map<string, number>();
  for (const t of state().transactions) {
    if (t.amount >= 0 || t.date < sinceIso || !t.category) continue;
    totals.set(t.category, (totals.get(t.category) ?? 0) + -t.amount);
  }
  return [...totals.entries()].sort((a, b) => b[1] - a[1]);
}

function answer(message: string): { tools: string[]; text: string } {
  const q = message.toLowerCase();
  const { start, daysInMonth, daysElapsed } = monthWindow();

  if (/budget|over|track|limit/.test(q)) {
    const rows = budgetStatuses();
    const risky = rows.filter((r) => r.status !== "under");
    const lines = rows.map(
      (r) =>
        `- ${r.category}: ${money(r.spent)} of ${money(r.limit)} (${r.pct_used.toFixed(0)}%), on pace for ${money(r.projected_end_of_period)}`,
    );
    const lead = risky.length
      ? `Heads up: ${risky.map((r) => r.category).join(" and ")} ${risky.length > 1 ? "are" : "is"} on pace to go over this month.`
      : "You're on track across all of your budgets this month.";
    return { tools: ["get_budget_status"], text: `${lead}\n\n${lines.join("\n")}` };
  }

  if (/subscri|recurring|bill|coming up|upcoming|planned/.test(q)) {
    const rows = recurringCharges();
    const monthly = rows.filter((r) => r.cadence_days >= 25 && r.cadence_days <= 35);
    const total = monthly.reduce((s, r) => s + r.typical_amount, 0);
    const lines = rows.map((r) => `- ${r.merchant}: ${money(r.typical_amount)} about every ${r.cadence_days} days`);
    return {
      tools: ["get_recurring_charges"],
      text: `I found ${rows.length} recurring charges, about ${money(total)} a month in total:\n\n${lines.join("\n")}`,
    };
  }

  if (/goal|save|saving|laptop|emergency/.test(q)) {
    const lines = goalStatuses().map(
      (g) =>
        `- ${g.name}: ${money(g.saved)} of ${money(g.target)} (${g.pct.toFixed(0)}%). You need ${money(g.required_weekly ?? 0)}/week to hit it by ${g.deadline}${g.on_track ? ", which looks doable." : ", which is a stretch."}`,
    );
    return { tools: ["get_goal_status"], text: `Here's where your goals stand:\n\n${lines.join("\n")}` };
  }

  if (/rent|end of (the )?month|forecast|make it|afford|cash ?flow/.test(q)) {
    const txns = state().transactions;
    const month = txns.filter((t) => t.date >= start);
    const income = month.filter((t) => t.amount > 0).reduce((s, t) => s + t.amount, 0);
    const spent = month.filter((t) => t.amount < 0).reduce((s, t) => s - t.amount, 0);
    const variable = month.filter((t) => t.amount < 0 && t.category !== "Rent").reduce((s, t) => s - t.amount, 0);
    const projectedSpend = spent + (variable / Math.max(1, daysElapsed)) * (daysInMonth - daysElapsed);

    // Expected paychecks for the rest of the month (biweekly from the last one).
    const paychecks = txns.filter((t) => t.merchant_name === "Campus Library Payroll");
    let expectedIncome = 0;
    if (paychecks.length) {
      const avgPay = paychecks.reduce((s, t) => s + t.amount, 0) / paychecks.length;
      const next = new Date(paychecks[0].date + "T12:00:00Z");
      const monthEnd = new Date(Date.UTC(next.getUTCFullYear(), new Date().getUTCMonth() + 1, 0, 23));
      for (next.setUTCDate(next.getUTCDate() + 14); next <= monthEnd; next.setUTCDate(next.getUTCDate() + 14)) {
        expectedIncome += avgPay;
      }
    }
    const net = income + expectedIncome - projectedSpend;
    const rentPaid = month.some((t) => t.category === "Rent");
    return {
      tools: ["get_transactions", "get_recurring_charges", "forecast_cashflow"],
      text:
        (rentPaid
          ? "Rent ($850.00) already went out on the 1st, so this month is covered. "
          : "Rent ($850.00) is due on the 1st. ") +
        `So far this month you've brought in ${money(income)} and spent ${money(spent)}` +
        (expectedIncome ? `, with about ${money(expectedIncome)} more in paychecks expected. ` : ". ") +
        `At your current pace you'll spend about ${money(projectedSpend)} by month end, ` +
        `leaving you ${net >= 0 ? "about " + money(net) + " ahead" : "about " + money(-net) + " short"} for next month's rent.` +
        (net < 0 ? " Cutting back on dining and coffee for the rest of the month would close most of that gap." : ""),
    };
  }

  if (/spend|spent|expens|biggest|where|categor|coffee|food|dining/.test(q)) {
    const since = new Date();
    since.setUTCDate(since.getUTCDate() - 30);
    const rows = spendByCategory(iso(since)).filter(([c]) => c !== "Rent").slice(0, 5);
    const lines = rows.map(([c, v]) => `- ${c}: ${money(v)}`);
    return {
      tools: ["get_transactions", "compare_to_previous_period"],
      text: `Your biggest categories over the last 30 days (excluding rent):\n\n${lines.join("\n")}\n\n${rows[0]?.[0] ?? "Groceries"} is where a small change would save the most.`,
    };
  }

  return {
    tools: [],
    text:
      "I'm running in demo mode, so my answers are scripted from sample data. Try asking:\n\n" +
      "- Am I over budget this month?\n- Will I make rent / where will I be at the end of the month?\n" +
      "- What subscriptions am I paying for?\n- Where did my money go this month?\n- How are my savings goals?\n\n" +
      "With the backend running, these go to a Claude agent that picks its own tools.",
  };
}

export async function demoAgentChat(
  message: string,
  _history: AgentHistoryMessage[],
  onEvent: (ev: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
  const { tools, text } = answer(message);
  for (const name of tools) {
    if (signal?.aborted) return;
    onEvent({ type: "tool_call", name });
    await sleep(450);
  }
  // Stream the answer in small chunks, like the real SSE endpoint.
  for (let i = 0; i < text.length; i += 6) {
    if (signal?.aborted) return;
    onEvent({ type: "text", delta: text.slice(i, i + 6) });
    await sleep(12);
  }
  onEvent({ type: "done" });
}
