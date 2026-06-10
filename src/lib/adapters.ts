/**
 * Map backend (snake_case, Plaid taxonomy) shapes into the design's
 * component types (src/types.ts). Category icon/color helpers tolerate
 * any category string (mock "Food and Drink", real Plaid "FOOD_AND_DRINK",
 * or a manual "Coffee") so the UI never breaks on an unknown category.
 */

import type { BTransaction, BBudgetStatus, BItem } from "./api";
import type { Transaction, Budget, ConnectedAccount } from "../types";

// --- Category cosmetics -----------------------------------------------------

const ICON_RULES: Array<[RegExp, string]> = [
  [/cafe|coffee|restaurant|dining|drink/, "coffee"],
  [/food|grocer/, "shopping_cart"],
  [/transport|transit|ride|uber|lyft|travel|flight|gas/, "local_taxi"],
  [/rent|housing|home/, "home"],
  [/income|payroll|deposit|stipend|salary/, "work"],
  [/health|beauty|medical|pharmacy/, "spa"],
  [/book|supply|supplies|education|school|tuition/, "menu_book"],
  [/software|subscription|entertainment|game|stream/, "subscriptions"],
];

const PALETTE: Array<{ color: string; bgColor: string }> = [
  { color: "primary", bgColor: "bg-primary/5" },
  { color: "secondary", bgColor: "bg-amber-100" },
  { color: "tertiary", bgColor: "bg-tertiary-fixed/10" },
  { color: "primary-container", bgColor: "bg-primary-fixed-dim/10" },
  { color: "secondary", bgColor: "bg-emerald-50" },
];

export function iconForCategory(category: string | null | undefined): string {
  const c = (category ?? "").toLowerCase();
  for (const [re, icon] of ICON_RULES) if (re.test(c)) return icon;
  return "category";
}

/** Dependency-free initials avatar (inline SVG data URI) from a display name.
 *  Used when a user hasn't set a custom avatar — no third-party image calls. */
export function avatarFor(name: string | null | undefined): string {
  const initials =
    (name || "")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || "")
      .join("") || "?";
  const svg =
    `<svg xmlns='http://www.w3.org/2000/svg' width='80' height='80'>` +
    `<rect width='80' height='80' rx='20' fill='#4343d5'/>` +
    `<text x='50%' y='50%' dy='.35em' text-anchor='middle' ` +
    `font-family='Manrope, sans-serif' font-size='32' font-weight='700' fill='#ffffff'>${initials}</text>` +
    `</svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

/** Deterministic color pick so a given category always looks the same. */
function paletteFor(category: string): { color: string; bgColor: string } {
  let hash = 0;
  for (let i = 0; i < category.length; i++) hash = (hash * 31 + category.charCodeAt(i)) | 0;
  return PALETTE[Math.abs(hash) % PALETTE.length];
}

/** "FOOD_AND_DRINK" / "Food and Drink" → "Food And Drink" for display. */
export function prettyCategory(category: string | null | undefined): string {
  if (!category) return "Uncategorized";
  return category
    .replace(/_/g, " ")
    .toLowerCase()
    .replace(/\b\w/g, (m) => m.toUpperCase());
}

// --- Date formatting --------------------------------------------------------

export function formatDisplayDate(iso: string): string {
  // iso is YYYY-MM-DD
  const d = new Date(iso + "T00:00:00");
  if (isNaN(d.getTime())) return iso;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const diffDays = Math.round((today.getTime() - d.getTime()) / 86_400_000);
  if (diffDays === 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays === -1) return "Tomorrow";
  return d.toLocaleDateString("en-US", { month: "short", day: "2-digit", year: "numeric" });
}

// --- Entity adapters --------------------------------------------------------

export function adaptTransaction(t: BTransaction): Transaction {
  const category = t.category ?? "Uncategorized";
  return {
    id: t.id,
    date: formatDisplayDate(t.date),
    timestamp: new Date(t.date + "T00:00:00").getTime() || 0,
    description: t.merchant_name || prettyCategory(category),
    category,
    amount: Number(t.amount),
    status: t.posted ? "Paid" : "Pending",
    icon: iconForCategory(category),
  };
}

export function adaptBudget(b: BBudgetStatus): Budget {
  const { color, bgColor } = paletteFor(b.category);
  return {
    id: b.budget_id,
    category: b.category,
    limit: Number(b.limit),
    spent: Number(b.spent),
    // Backend: under | warning | over → design: on track | need attention
    status: b.status === "under" ? "on track" : "need attention",
    color,
    bgColor,
    icon: iconForCategory(b.category),
  };
}

/**
 * Items carry no balance from the backend, so we surface net synced activity
 * for that account (sum of its transactions) as a tracked balance.
 */
export function adaptItem(item: BItem, transactions: BTransaction[]): ConnectedAccount {
  const balance = transactions
    .filter((t) => t.item_id === item.id)
    .reduce((sum, t) => sum + Number(t.amount), 0);
  return {
    id: item.id,
    bankName: item.institution_name || "Linked Bank",
    type: "Checking",
    lastFour: item.plaid_item_id.slice(-4).toUpperCase(),
    balance,
    status: "ACTIVE",
    icon: "account_balance",
  };
}

/** Distinct categories present in real data — drives category pickers so
 *  budgets and manual entries share the same join keys as synced data. */
export function deriveCategories(transactions: Transaction[], budgets: Budget[]): string[] {
  const set = new Set<string>();
  for (const t of transactions) if (t.category) set.add(t.category);
  for (const b of budgets) set.add(b.category);
  return Array.from(set).sort();
}
