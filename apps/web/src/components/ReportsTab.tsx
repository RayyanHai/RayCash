import React, { useState } from "react";
import { Budget, Transaction } from "../types";
import type { BGoalStatus, BRecurringCandidate } from "../lib/api";

interface ReportsTabProps {
  budgets: Budget[];
  transactions: Transaction[];
  goals: BGoalStatus[];
  recurring: BRecurringCandidate[];
}

const cadenceLabel = (days: number) => {
  if (days <= 9) return "Weekly";
  if (days <= 18) return "Biweekly";
  if (days <= 45) return "Monthly";
  return "Occasional";
};

export default function ReportsTab({ transactions, goals, recurring }: ReportsTabProps) {
  const [hoveredSlice, setHoveredSlice] = useState<number | null>(null);

  // Spend breakdown across ALL real categories (realized expenses only —
  // planned/future-dated entries are excluded so "Total Spent" is accurate).
  const nowMs = Date.now();
  const catTotals = new Map<string, number>();
  for (const t of transactions) {
    if (t.amount >= 0) continue; // expenses only
    if (t.timestamp && t.timestamp > nowMs) continue; // exclude planned/future
    const key = t.category || "Uncategorized";
    catTotals.set(key, (catTotals.get(key) || 0) + Math.abs(t.amount));
  }
  const catEntries = [...catTotals.entries()].sort((a, b) => b[1] - a[1]);
  const colors = ["#4343d5", "#f59e0b", "#ec4899", "#10b981", "#6366f1", "#0ea5e9", "#a855f7"];

  const totalBudgetSpent = catEntries.reduce((sum, [, v]) => sum + v, 0);

  // Math for SVG Donut
  const radius = 50;
  const strokeWidth = 14;
  const circumference = 2 * Math.PI * radius; // 314.159

  let accumulatedAngle = 0;
  const slices = catEntries.map(([category, spent], idx) => {
    const percentage = totalBudgetSpent > 0 ? spent / totalBudgetSpent : 0;
    const strokeDashoffset = circumference - percentage * circumference;
    const strokeDasharray = `${circumference} ${circumference}`;
    const rotation = accumulatedAngle;
    accumulatedAngle += percentage * 360;

    return {
      id: category,
      category,
      spent,
      percentage: Math.round(percentage * 100),
      strokeDashoffset,
      strokeDasharray,
      rotation,
      color: colors[idx % colors.length]
    };
  });

  // Recurring/subscription charges detected by the backend from real history.
  const triggers = recurring.map((r, i) => {
    const amt = Math.abs(r.typical_amount);
    return {
      id: "rec_" + i,
      title: r.merchant,
      desc: `Detected recurring charge — about every ${r.cadence_days} days (${Math.round(
        r.confidence * 100
      )}% confidence over ${r.sample_count} charges).`,
      frequency: cadenceLabel(r.cadence_days),
      avgCost: `$${amt.toFixed(2)}`,
      impactLevel: amt >= 50 ? "HIGH" : amt >= 15 ? "MEDIUM" : "LOW",
    };
  });

  // Real savings goals + computed progress from the backend.
  const milestones = goals.map((g) => ({
    name: g.name,
    current: g.saved,
    goal: g.target,
    deadline: g.deadline
      ? new Date(g.deadline + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" })
      : g.pct >= 100
        ? "Achieved"
        : "No deadline",
    completed: g.pct >= 100,
  }));

  return (
    <div className="space-y-6">
      
      {/* 2-Column layout: Breakdown on Left, Triggers & Milestones on Right */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* SVG Donut Segment breakdown */}
        <div className="glass-card rounded-3xl p-6 shadow-sm flex flex-col justify-between text-left">
          <div>
            <h3 className="font-display font-extrabold text-on-background text-lg leading-snug">
              Term Spend Distribution
            </h3>
            <p className="text-xs text-on-surface-variant font-medium mb-6">
              Where your money went, across all synced spending categories
            </p>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-around gap-6 h-64">
            {/* SVG Interactive Ring */}
            <div className="relative w-44 h-44 flex items-center justify-center">
              <svg className="w-full h-full transform -rotate-90" viewBox="0 0 140 140">
                {slices.map((slice, idx) => (
                  <circle
                    key={slice.id}
                    cx="70"
                    cy="70"
                    r={radius}
                    fill="transparent"
                    stroke={slice.color}
                    strokeWidth={strokeWidth}
                    strokeDasharray={slice.strokeDasharray}
                    strokeDashoffset={slice.strokeDashoffset}
                    transform={`rotate(${slice.rotation} 70 70)`}
                    strokeLinecap="round"
                    className="transition-all duration-300 cursor-pointer hover:stroke-[16px]"
                    onMouseEnter={() => setHoveredSlice(idx)}
                    onMouseLeave={() => setHoveredSlice(null)}
                  />
                ))}
              </svg>

              {/* Central Text Panel */}
              <div className="absolute text-center">
                <p className="text-[10px] uppercase font-bold text-zinc-400">
                  {hoveredSlice !== null ? slices[hoveredSlice].category : "Total Spent"}
                </p>
                <p className="text-lg font-display font-black text-on-background">
                  $
                  {(hoveredSlice !== null 
                    ? slices[hoveredSlice].spent 
                    : totalBudgetSpent
                  ).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                </p>
                <p className="text-[10px] text-zinc-400 font-mono">
                  {hoveredSlice !== null ? `${slices[hoveredSlice].percentage}%` : "100% distribution"}
                </p>
              </div>
            </div>

            {/* Legend checklist */}
            <div className="space-y-2.5 w-full sm:w-auto">
              {slices.map((slice, idx) => (
                <div 
                  key={slice.id}
                  className={`flex items-center gap-3 px-3 py-1.5 rounded-xl transition-all ${
                    hoveredSlice === idx ? "bg-slate-100" : ""
                  }`}
                  onMouseEnter={() => setHoveredSlice(idx)}
                  onMouseLeave={() => setHoveredSlice(null)}
                >
                  <span className="w-3 h-3 rounded-md" style={{ backgroundColor: slice.color }}></span>
                  <div className="text-left">
                    <p className="text-xs font-bold text-on-background leading-none mb-0.5">{slice.category}</p>
                    <p className="text-[10px] text-zinc-400 font-medium">
                      ${slice.spent.toLocaleString("en-US", { minimumFractionDigits: 0 })} ({slice.percentage}%)
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Financial Milestones & Savings Goals tracker */}
        <div className="glass-card rounded-3xl p-6 shadow-sm text-left">
          <h3 className="font-display font-extrabold text-on-background text-lg leading-snug mb-1">
            Savings Goal Metres
          </h3>
          <p className="text-xs text-on-surface-variant font-medium mb-6">
            Projections towards summer university costs
          </p>

          <div className="space-y-5">
            {milestones.length === 0 && (
              <div className="text-center py-8 text-zinc-400">
                <span className="material-symbols-outlined text-[36px] text-zinc-300 mb-2 block">savings</span>
                <p className="text-xs font-bold text-on-background">No savings goals yet</p>
                <p className="text-[11px] leading-relaxed">Goals you create will show progress here.</p>
              </div>
            )}
            {milestones.map((item, idx) => {
              const perc = Math.min(Math.round((item.current / item.goal) * 100), 100);
              return (
                <div key={idx} className="p-4 bg-surface-container rounded-2xl border border-outline-variant/10">
                  <div className="flex justify-between items-start mb-2">
                    <div className="text-left">
                      <p className="text-xs font-bold text-on-background">{item.name}</p>
                      <p className="text-[9.5px] text-zinc-400 font-semibold">Target Deadline: {item.deadline}</p>
                    </div>
                    <span className={`text-[10px] font-sans font-extrabold uppercase px-2 py-0.5 rounded-md ${
                      perc === 100 
                        ? "bg-emerald-50 text-emerald-600 border border-emerald-100" 
                        : "bg-primary/5 text-primary"
                    }`}>
                      {perc === 100 ? "Achieved" : `${perc}% Saved`}
                    </span>
                  </div>

                  <div className="w-full bg-slate-200/50 rounded-full h-2.5 overflow-hidden">
                    <div 
                      className={`h-full rounded-full transition-all duration-500 ${perc === 100 ? "bg-emerald-500" : "bg-primary"}`} 
                      style={{ width: `${perc}%` }}
                    ></div>
                  </div>

                  <div className="flex justify-between items-center text-[10px] font-mono text-zinc-400 mt-2 font-bold">
                    <span>${item.current} accumulated</span>
                    <span>Goal: ${item.goal}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

      </div>

      {/* Heavy Campus Spend Triggers section */}
      <div className="glass-card rounded-3xl p-6 shadow-sm text-left">
        <div className="mb-5">
          <h3 className="font-display font-extrabold text-on-background text-lg leading-snug">
            Recurring Charges Detected
          </h3>
          <p className="text-xs text-on-surface-variant font-medium">
            Subscriptions &amp; repeat charges RayCash found in your synced transaction history
          </p>
        </div>

        {triggers.length === 0 ? (
          <div className="text-center py-8 text-zinc-400">
            <span className="material-symbols-outlined text-[36px] text-zinc-300 mb-2 block">autorenew</span>
            <p className="text-xs font-bold text-on-background">No recurring charges detected yet</p>
            <p className="text-[11px] leading-relaxed">
              As more transactions sync, repeat charges (subscriptions, bills) will appear here.
            </p>
          </div>
        ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {triggers.map((item) => (
            <div key={item.id} className="p-4 rounded-2xl bg-surface-container border border-outline-variant/10 flex flex-col justify-between hover:border-outline-variant/35 transition-all">
              <div className="space-y-2">
                <div className="flex justify-between items-center">
                  <span className="font-display font-black text-xs text-on-background leading-normal">
                    {item.title}
                  </span>
                  <span className={`text-[9px] font-mono font-black px-1.5 py-0.5 rounded uppercase ${
                    item.impactLevel === "HIGH" 
                      ? "bg-rose-50 text-rose-600 border border-rose-100" 
                      : item.impactLevel === "MEDIUM" 
                        ? "bg-amber-50 text-amber-600 border border-amber-100" 
                        : "bg-teal-50 text-teal-600"
                  }`}>
                    {item.impactLevel} Leak
                  </span>
                </div>

                <p className="text-[11.5px] text-on-surface-variant leading-relaxed">
                  {item.desc}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-outline-variant/10 flex justify-between items-center text-[10.5px] font-sans font-semibold text-zinc-500">
                <span>Occurrence: <strong>{item.frequency}</strong></span>
                <span>Avg: <strong className="text-on-background">{item.avgCost}</strong></span>
              </div>
            </div>
          ))}
        </div>
        )}
      </div>

    </div>
  );
}
