import React, { useState } from "react";
import { Transaction, ConnectedAccount, Budget } from "../types";

interface OverviewTabProps {
  accounts: ConnectedAccount[];
  transactions: Transaction[];
  budgets: Budget[];
  onJumpToTab: (tabId: string) => void;
  onOpenAddTransactionModal: () => void;
  onOpenAddCashModal: () => void;
}

export default function OverviewTab({
  accounts,
  transactions,
  budgets,
  onJumpToTab,
  onOpenAddTransactionModal,
  onOpenAddCashModal
}: OverviewTabProps) {
  const [activeTooltip, setActiveTooltip] = useState<number | null>(null);

  // Realized = already happened. Planned/future-dated entries are excluded
  // from spend/income totals so they don't read as money already spent.
  const now = Date.now();
  const realized = transactions.filter(t => !t.timestamp || t.timestamp <= now);
  const plannedExpense = Math.abs(
    transactions
      .filter(t => t.timestamp && t.timestamp > now && t.amount < 0)
      .reduce((sum, t) => sum + t.amount, 0)
  );

  const totalIncome = realized
    .filter(t => t.amount > 0)
    .reduce((sum, t) => sum + t.amount, 0);

  const totalExpense = Math.abs(
    realized
      .filter(t => t.amount < 0)
      .reduce((sum, t) => sum + t.amount, 0)
  );

  const netSavings = totalIncome - totalExpense;

  // Net balance = sum of net synced activity across linked accounts. With no
  // linked accounts yet, fall back to net cash flow from the ledger.
  const chaseChecking = accounts.length
    ? accounts.reduce((sum, a) => sum + a.balance, 0)
    : netSavings;

  // Ray's Briefs — derived from the user's real budgets/transactions (no fakes).
  const briefs: { icon: string; color: string; title: string; text: string }[] = [];
  const overBudget = budgets.filter(b => b.spent > b.limit);
  const nearLimit = budgets.filter(b => b.spent <= b.limit && b.limit > 0 && b.spent / b.limit >= 0.8);
  if (overBudget.length) {
    const b = overBudget[0];
    briefs.push({
      icon: "warning", color: "text-rose-300",
      title: "Over budget",
      text: `You're over your ${b.category} budget — $${b.spent.toFixed(2)} spent of a $${b.limit.toFixed(0)} limit. Ease off here to recover.`,
    });
  } else if (nearLimit.length) {
    const b = nearLimit[0];
    briefs.push({
      icon: "insights", color: "text-amber-300",
      title: "Approaching a limit",
      text: `Your ${b.category} budget is at ${Math.round((b.spent / b.limit) * 100)}% ($${b.spent.toFixed(2)} of $${b.limit.toFixed(0)}). Worth slowing down.`,
    });
  }
  briefs.push({
    icon: netSavings >= 0 ? "gpp_good" : "trending_down",
    color: netSavings >= 0 ? "text-green-300" : "text-rose-300",
    title: netSavings >= 0 ? "Net positive" : "Spending over income",
    text: netSavings >= 0
      ? `Across your synced ledger you're net +$${netSavings.toFixed(2)} (income minus spend). Keep it up.`
      : `Your spending is $${Math.abs(netSavings).toFixed(2)} over your recorded income. Tighten the top categories.`,
  });
  if (plannedExpense > 0) {
    briefs.push({
      icon: "event", color: "text-pink-300",
      title: "Planned ahead",
      text: `You have $${plannedExpense.toFixed(2)} in planned/future expenses logged. They're tracked but not counted as spent yet.`,
    });
  }
  const topBriefs = briefs.slice(0, 3);

  // Weekly trend: sum of expenses per weekday over the last 7 days.
  const daysOfWeek = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const spendingByDay = (() => {
    const totals = [0, 0, 0, 0, 0, 0, 0]; // index 0 = Mon
    const now = Date.now();
    const weekAgo = now - 7 * 86_400_000;
    for (const t of transactions) {
      if (t.amount >= 0 || !t.timestamp || t.timestamp < weekAgo || t.timestamp > now) continue;
      const jsDay = new Date(t.timestamp).getDay(); // 0 = Sun
      const idx = (jsDay + 6) % 7; // shift so Mon = 0
      totals[idx] += Math.abs(t.amount);
    }
    return totals;
  })();

  return (
    <div className="space-y-6">
      {/* 4-Column Key Metrics Section */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        {/* Metric 1: Portfolio Balance */}
        <div className="glass-card rounded-3xl p-5 shadow-sm relative overflow-hidden group hover:shadow-md transition-all duration-300">
          <div className="absolute right-4 top-4 w-12 h-12 bg-primary/5 rounded-2xl flex items-center justify-center text-primary group-hover:scale-105 transition-all">
            <span className="material-symbols-outlined text-[24px] material-fill">account_balance_wallet</span>
          </div>
          <p className="text-[12px] font-bold text-on-surface-variant uppercase tracking-wider mb-1">
            Current Portfolio Balance
          </p>
          <p className="text-2xl font-display font-extrabold text-on-background tracking-tight">
            ${chaseChecking.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </p>
          <div className="mt-2.5 flex items-center gap-1.5 text-zinc-400 text-[11px] font-semibold">
            <span className="material-symbols-outlined text-[13px] text-emerald-500 font-bold">arrow_upward</span>
            <span className="text-emerald-500 font-bold">+18%</span>
            <span>vs previous term</span>
          </div>
        </div>

        {/* Metric 2: Expenses */}
        <div className="glass-card rounded-3xl p-5 shadow-sm relative overflow-hidden group hover:shadow-md transition-all duration-300">
          <div className="absolute right-4 top-4 w-12 h-12 bg-amber-50 rounded-2xl flex items-center justify-center text-amber-600 group-hover:scale-105 transition-all">
            <span className="material-symbols-outlined text-[24px] material-fill">shopping_cart</span>
          </div>
          <p className="text-[12px] font-bold text-on-surface-variant uppercase tracking-wider mb-1">
            Total Term Spend
          </p>
          <p className="text-2xl font-display font-extrabold text-on-background tracking-tight text-amber-700">
            ${totalExpense.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </p>
          <div className="mt-2.5 flex items-center gap-1.5 text-[11px] font-semibold text-rose-500">
            <span className="material-symbols-outlined text-[13px] font-bold">trending_up</span>
            <span>Over cafeteria budget</span>
          </div>
        </div>

        {/* Metric 3: Total Income */}
        <div className="glass-card rounded-3xl p-5 shadow-sm relative overflow-hidden group hover:shadow-md transition-all duration-300">
          <div className="absolute right-4 top-4 w-12 h-12 bg-emerald-50 rounded-2xl flex items-center justify-center text-emerald-600 group-hover:scale-105 transition-all">
            <span className="material-symbols-outlined text-[24px] material-fill">payments</span>
          </div>
          <p className="text-[12px] font-bold text-on-surface-variant uppercase tracking-wider mb-1">
            Total Term Income
          </p>
          <p className="text-2xl font-display font-extrabold text-emerald-600 tracking-tight">
            ${totalIncome.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </p>
          <div className="mt-2.5 flex items-center gap-1.5 text-zinc-400 text-[11px] font-semibold">
            <span className="material-symbols-outlined text-[13px] text-emerald-500">check_circle</span>
            <span>Internship + Stipend</span>
          </div>
        </div>

        {/* Metric 4: Net Savings */}
        <div className="glass-card rounded-3xl p-5 shadow-sm relative overflow-hidden group hover:shadow-md transition-all duration-300">
          <div className="absolute right-4 top-4 w-12 h-12 bg-purple-50 rounded-2xl flex items-center justify-center text-purple-600 group-hover:scale-105 transition-all">
            <span className="material-symbols-outlined text-[24px] material-fill">savings</span>
          </div>
          <p className="text-[12px] font-bold text-on-surface-variant uppercase tracking-wider mb-1">
            Net Term Savings
          </p>
          <p className="text-2xl font-display font-extrabold text-purple-700 tracking-tight">
            ${netSavings.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </p>
          <div className="mt-2.5 flex items-center gap-1.5 text-zinc-400 text-[11px] font-semibold">
            <span className="text-purple-600 font-bold">&#10004; On Target</span>
            <span>For summer textbook fees</span>
          </div>
        </div>
      </div>

      {/* Main Content Split Grid: Graph, Ray recommendations, Recent Activity & Linked Banks */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Left Column Span 2: Spending Trends & Activity */}
        <div className="lg:col-span-2 space-y-6">
          
          {/* Bento spending trend graph */}
          <div className="glass-card rounded-3xl p-6 shadow-sm">
            <div className="flex justify-between items-center mb-6">
              <div>
                <h3 className="font-display font-extrabold text-on-background text-lg leading-snug">
                  Spending Trends This Week
                </h3>
                <p className="text-xs text-on-surface-variant font-medium">Daily transaction volumes in dollar values</p>
              </div>

              <div className="flex gap-1 bg-surface-container-high p-1 rounded-xl">
                <button className="bg-white text-primary text-[10px] font-extrabold px-3 py-1.5 rounded-lg shadow-xs cursor-pointer">
                  7D
                </button>
                <button className="text-on-surface-variant text-[10px] font-bold px-3 py-1.5 rounded-lg hover:text-on-surface cursor-pointer">
                  30D
                </button>
              </div>
            </div>

            {/* Custom Interactive SVG / CSS Chart */}
            <div className="h-56 flex items-end justify-between px-2 pt-6 pb-2 relative">
              {/* Background Guideline Rules */}
              <div className="absolute inset-x-0 top-0 border-t border-outline-variant/10"></div>
              <div className="absolute inset-x-0 top-1/3 border-t border-outline-variant/10"></div>
              <div className="absolute inset-x-0 top-2/3 border-t border-outline-variant/10"></div>
              <div className="absolute inset-x-0 bottom-8 border-t border-outline-variant/15"></div>

              {/* Day Columns */}
              {spendingByDay.map((value, idx) => {
                const maxVal = 160;
                const columnHeightPercentage = Math.min((value / maxVal) * 80 + 5, 85);
                const isHovered = activeTooltip === idx;

                return (
                  <div
                    key={idx}
                    className="flex flex-col items-center flex-1 group z-10"
                    onMouseEnter={() => setActiveTooltip(idx)}
                    onMouseLeave={() => setActiveTooltip(null)}
                  >
                    {/* Interactive Tooltip Card */}
                    <div
                      className={`absolute bottom-full mb-2 bg-inverse-surface text-inverse-on-surface px-2.5 py-1.5 rounded-xl text-[10px] font-mono leading-none shadow-md transition-all duration-200 pointer-events-none ${
                        isHovered ? "opacity-100 scale-100 translate-y-0" : "opacity-0 scale-95 translate-y-1"
                      }`}
                      style={{ transformOrigin: "bottom center" }}
                    >
                      <p className="font-bold text-center mb-0.5">{daysOfWeek[idx]}</p>
                      <p className="text-yellow-400 font-extrabold">${value.toFixed(2)}</p>
                    </div>

                    {/* Chart Bar */}
                    <div className="w-8 sm:w-12 bg-surface-container-highest rounded-t-xl overflow-hidden h-40 flex items-end justify-center">
                      <div
                        className={`w-full rounded-t-xl transition-all duration-500 cursor-pointer ${
                          value > 50
                            ? "bg-amber-400 hover:bg-amber-500"
                            : "bg-primary hover:bg-opacity-90"
                        }`}
                        style={{ height: `${columnHeightPercentage}%` }}
                      ></div>
                    </div>

                    {/* X-Axis Label */}
                    <span className="text-[11px] font-bold text-on-surface-variant mt-2.5">
                      {daysOfWeek[idx]}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Recent Activity Mini Ledger */}
          <div className="glass-card rounded-3xl p-6 shadow-sm">
            <div className="flex justify-between items-center mb-5">
              <div>
                <h3 className="font-display font-extrabold text-on-background text-lg leading-snug">
                  Recent Ledger Entries
                </h3>
                <p className="text-xs text-on-surface-variant font-medium">Deterministic synced balance ledger</p>
              </div>

              <button
                onClick={() => onJumpToTab("transactions")}
                className="flex items-center gap-1.5 text-xs font-bold text-primary hover:underline cursor-pointer"
              >
                <span>View Full Ledger</span>
                <span className="material-symbols-outlined text-[14px]">arrow_forward</span>
              </button>
            </div>

            {/* List entry items */}
            <div className="divide-y divide-outline-variant/10">
              {transactions.slice(0, 5).map((trans) => {
                const isNegative = trans.amount < 0;
                return (
                  <div key={trans.id} className="py-3.5 flex items-center justify-between hover:bg-surface-container-low/30 px-2 rounded-2xl transition-all">
                    <div className="flex items-center gap-3.5">
                      <div className={`w-10 h-10 rounded-2xl flex items-center justify-center border text-on-surface-variant ${
                        trans.category === "Income"
                          ? "bg-emerald-50 border-emerald-100 text-emerald-600"
                          : "bg-surface-container border-outline-variant/10 text-on-surface-variant"
                      }`}>
                        <span className="material-symbols-outlined text-[20px]">{trans.icon}</span>
                      </div>
                      <div className="text-left">
                        <p className="text-xs font-bold text-on-background">{trans.description}</p>
                        <div className="flex items-center gap-1.5 mt-0.5">
                          <span className="text-[10px] text-zinc-400 font-semibold">{trans.date}</span>
                          <span className="w-1 h-1 rounded-full bg-zinc-200"></span>
                          <span className="text-[10px] text-on-surface-variant font-bold bg-surface-container px-2 py-0.5 rounded-full uppercase scale-90">
                            {trans.category}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="text-right">
                      <p className={`text-xs font-display font-black ${isNegative ? "text-on-background" : "text-emerald-600"}`}>
                        {isNegative ? "-" : "+"}${Math.abs(trans.amount).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                      </p>
                      <span className={`text-[9.5px] font-sans font-extrabold uppercase py-0.5 px-2 rounded-full ${
                        trans.status === "Paid"
                          ? "bg-slate-100 text-zinc-600"
                          : "bg-amber-50 text-amber-600 border border-amber-100"
                      }`}>
                        {trans.status}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

        </div>

        {/* Right Column Span 1: Ray Advice & Accounts */}
        <div className="space-y-6">

          {/* Ray recommendations Brief block */}
          <div className="p-6 rounded-3xl bg-primary text-white shadow-lg relative overflow-hidden group">
            {/* Visual glow element */}
            <div className="absolute right-0 top-0 -mr-16 -mt-16 w-48 h-48 bg-white/10 rounded-full blur-2xl group-hover:scale-110 transition-all duration-500"></div>

            <div className="flex items-center gap-3.5 mb-4 relative z-10">
              <div className="w-11 h-11 bg-white/15 rounded-2xl flex items-center justify-center border border-white/20">
                <span className="material-symbols-outlined text-white material-fill text-[24px]">smart_toy</span>
              </div>
              <div className="text-left">
                <h4 className="font-display font-extrabold text-md leading-tight">Ray's Briefs</h4>
                <p className="text-[10px] text-white/70 uppercase font-black tracking-wider">AI Spend Coach</p>
              </div>
            </div>

            <div className="space-y-4 text-xs font-sans relative z-10 mb-5">
              {topBriefs.map((brief, i) => (
                <div key={i} className="flex gap-2.5 items-start bg-white/10 p-3 rounded-2xl border border-white/5">
                  <span className={`material-symbols-outlined ${brief.color} text-[18px]`}>{brief.icon}</span>
                  <p className="leading-relaxed text-white/95">
                    <strong>{brief.title}</strong>: {brief.text}
                  </p>
                </div>
              ))}
            </div>

            <button
              onClick={() => onJumpToTab("ray")}
              className="w-full bg-white text-primary font-display font-extrabold py-3 rounded-2xl text-xs hover:brightness-105 active:scale-95 transition-all shadow-sm cursor-pointer"
            >
              Consult Ray AI Coach
            </button>
          </div>

          {/* Quick Actions Panel */}
          <div className="glass-card rounded-3xl p-5 shadow-sm">
            <h4 className="font-display font-extrabold text-on-background text-sm mb-4 text-left">Quick Ledger Actions</h4>
            <div className="grid grid-cols-2 gap-3">
              <button
                onClick={onOpenAddTransactionModal}
                className="flex flex-col items-center justify-center p-4 bg-primary/5 hover:bg-primary/10 border border-primary/10 rounded-2xl text-primary transition-all active:scale-95 cursor-pointer text-center"
              >
                <span className="material-symbols-outlined mb-2 text-[22px] material-fill">add</span>
                <span className="text-[11px] font-bold">Add Expense</span>
              </button>

              <button
                onClick={onOpenAddCashModal}
                className="flex flex-col items-center justify-center p-4 bg-emerald-50 hover:bg-emerald-100/75 border border-emerald-100 rounded-2xl text-emerald-600 transition-all active:scale-95 cursor-pointer text-center"
              >
                <span className="material-symbols-outlined mb-2 text-[22px] material-fill">attach_money</span>
                <span className="text-[11px] font-bold">Add Income</span>
              </button>

              <button
                onClick={() => onJumpToTab("budgeting")}
                className="flex flex-col items-center justify-center p-4 bg-slate-50 hover:bg-slate-100 border border-slate-200/50 rounded-2xl text-zinc-600 transition-all active:scale-95 cursor-pointer text-center"
              >
                <span className="material-symbols-outlined mb-2 text-[22px] material-fill">account_balance_wallet</span>
                <span className="text-[11px] font-bold">Set Budget</span>
              </button>

              <button
                onClick={() => onJumpToTab("ray")}
                className="flex flex-col items-center justify-center p-4 bg-purple-50 hover:bg-purple-100 border border-purple-200/50 rounded-2xl text-purple-600 transition-all active:scale-95 cursor-pointer text-center"
              >
                <span className="material-symbols-outlined mb-2 text-[22px] material-fill">smart_toy</span>
                <span className="text-[11px] font-bold">Ask Ray Coach</span>
              </button>
            </div>
          </div>

          {/* Interactive Connected Accounts Card */}
          <div className="glass-card rounded-3xl p-5 shadow-sm">
            <div className="flex justify-between items-center mb-4">
              <h4 className="font-display font-extrabold text-on-background text-sm text-left">Linked Accounts</h4>
              <span className="text-[10px] font-bold text-zinc-400">Plaid Secure</span>
            </div>

            <div className="space-y-3">
              {accounts.map((acc) => (
                <div key={acc.id} className="p-3.5 bg-surface-container rounded-2xl border border-outline-variant/10 hover:border-outline-variant/30 transition-all">
                  <div className="flex justify-between items-center">
                    <div className="flex items-center gap-3">
                      <div className="w-9 h-9 rounded-xl bg-white flex items-center justify-center text-on-surface-variant border border-outline-variant/15 shadow-2xs">
                        <span className="material-symbols-outlined text-[18px]">{acc.icon}</span>
                      </div>
                      <div className="text-left">
                        <p className="text-xs font-bold text-on-background">{acc.bankName}</p>
                        <p className="text-[9px] text-zinc-400 font-semibold uppercase">{acc.type} •••• {acc.lastFour}</p>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className={`text-xs font-display font-black ${acc.balance >= 0 ? "text-on-background" : "text-rose-600"}`}>
                        ${acc.balance.toLocaleString("en-US", { minimumFractionDigits: 2 })}
                      </p>
                      <span className="inline-block text-[8.5px] font-sans font-extrabold text-emerald-500 bg-emerald-50 px-1.5 py-0.2 ml-auto rounded-md uppercase">
                        {acc.status}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

        </div>

      </div>
    </div>
  );
}
