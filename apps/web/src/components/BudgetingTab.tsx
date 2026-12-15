import React, { useState } from "react";
import { Budget } from "../types";

interface BudgetingTabProps {
  budgets: Budget[];
  onUpdateBudgetLimit: (id: string, newLimit: number) => void;
  onAddBudget: (newBudget: Budget) => void;
  /** Real category strings to budget against (so "spent" matches synced data). */
  categories?: string[];
}

const FALLBACK_CATEGORIES = [
  "Supplies",
  "Transport",
  "Rent",
  "Entertainment",
  "Education",
  "Cafe & Restaurants",
  "Health & Beauty",
  "Food & Groceries"
];

export default function BudgetingTab({ budgets, onUpdateBudgetLimit, onAddBudget, categories }: BudgetingTabProps) {
  const [showAddBudgetModal, setShowAddBudgetModal] = useState(false);
  const [newCategory, setNewCategory] = useState("");
  const [newLimit, setNewLimit] = useState("");

  // States for adjusting existing limits
  const [editingBudgetId, setEditingBudgetId] = useState<string | null>(null);
  const [tempLimit, setTempLimit] = useState("");

  // Prefer real transaction categories (untracked ones first) so a new budget
  // joins against actual spend. Fall back to a generic list when empty.
  const tracked = new Set(budgets.map((b) => b.category.toLowerCase()));
  const source = categories && categories.length ? categories : FALLBACK_CATEGORIES;
  const categoriesAvailable = source.filter((c) => !tracked.has(c.toLowerCase()));
  const selectedCategory = newCategory || categoriesAvailable[0] || "";

  const handleCreateBudget = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newLimit.trim() || isNaN(parseFloat(newLimit)) || parseFloat(newLimit) <= 0 || !selectedCategory) return;

    // Check if category is already tracked
    const exists = budgets.find(b => b.category.toLowerCase() === selectedCategory.toLowerCase());
    if (exists) {
      alert(`You are already monitoring '${selectedCategory}'. Please modify its limit directly.`);
      return;
    }

    const budgetVal = parseFloat(newLimit);
    const newB: Budget = {
      id: "b_" + Date.now(),
      category: selectedCategory,
      limit: budgetVal,
      spent: 0,
      status: "on track",
      color: "primary",
      bgColor: "bg-primary/5",
      icon: getIconForCategory(selectedCategory)
    };

    onAddBudget(newB);
    setNewLimit("");
    setShowAddBudgetModal(false);
  };

  const getIconForCategory = (cat: string) => {
    switch (cat) {
      case "Supplies": return "menu_book";
      case "Transport": return "local_taxi";
      case "Rent": return "home";
      case "Entertainment": return "sports_esports";
      case "Education": return "school";
      case "Cafe & Restaurants": return "coffee";
      case "Health & Beauty": return "spa";
      case "Food & Groceries": return "shopping_cart";
      default: return "category";
    }
  };

  const startEditLimit = (b: Budget) => {
    setEditingBudgetId(b.id);
    setTempLimit(b.limit.toString());
  };

  const saveEditLimit = (id: string) => {
    const lim = parseFloat(tempLimit);
    if (!isNaN(lim) && lim > 0) {
      onUpdateBudgetLimit(id, lim);
    }
    setEditingBudgetId(null);
  };

  const totalAllocated = budgets.reduce((sum, b) => sum + b.limit, 0);
  const totalSpent = budgets.reduce((sum, b) => sum + b.spent, 0);
  const progressPercent = totalAllocated > 0 ? Math.min(Math.round((totalSpent / totalAllocated) * 100), 100) : 0;

  return (
    <div className="space-y-6">
      
      {/* Top Banner stats row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 bg-white p-6 rounded-3xl border border-outline-variant/10 shadow-3xs text-left">
        <div className="space-y-1">
          <p className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider">
            Total Term Budget Allowed
          </p>
          <p className="text-2xl font-display font-extrabold text-on-background tracking-tight">
            ${totalAllocated.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </p>
          <span className="text-[10px] text-zinc-400 font-semibold">Allocated across {budgets.length} sectors</span>
        </div>

        <div className="space-y-1">
          <p className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider">
            Total Accumulated Spent
          </p>
          <p className="text-2xl font-display font-extrabold text-amber-700 tracking-tight">
            ${totalSpent.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </p>
          <span className="text-[10px] text-zinc-400 font-semibold">Updates on banking ledge synchronization</span>
        </div>

        {/* Global budget utilization progress bar */}
        <div className="space-y-2 flex flex-col justify-center">
          <div className="flex justify-between items-center text-xs font-bold font-display">
            <span className="text-on-surface-variant">Capital Burn Rate</span>
            <span className="text-primary">{progressPercent}% spent</span>
          </div>
          <div className="w-full bg-slate-100 rounded-full h-3.5 overflow-hidden">
            <div 
              className="bg-primary h-full rounded-full transition-all duration-500" 
              style={{ width: `${progressPercent}%` }}
            ></div>
          </div>
        </div>
      </div>

      {/* Main Budget Grid with custom widgets */}
      <div className="flex justify-between items-center bg-white/70 px-5 py-4 rounded-2xl border border-outline-variant/10">
        <h4 className="font-display font-extrabold text-on-background text-base">Active Budgets ({budgets.length})</h4>
        
        <button
          onClick={() => setShowAddBudgetModal(true)}
          className="flex items-center gap-1.5 text-xs font-bold text-primary bg-primary/5 hover:bg-primary/10 border border-primary/10 px-4 py-2 rounded-xl transition-all cursor-pointer"
        >
          <span className="material-symbols-outlined text-[16px] font-extrabold">add</span>
          <span>Monitor Category</span>
        </button>
      </div>

      {/* Grid of Budget Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-6">
        {budgets.map((b) => {
          const percent = Math.min(Math.round((b.spent / b.limit) * 100), 100);
          const isWarning = percent >= 95;
          const isPendingAttention = percent >= 80 && percent < 95;
          
          // Circular SVG values
          const radius = 28;
          const stroke = 5.5;
          const circum = 2 * Math.PI * radius; // 175.92
          const strokeOffset = circum - (percent / 100) * circum;

          const isEditing = editingBudgetId === b.id;

          return (
            <div 
              key={b.id} 
              className={`glass-card rounded-3xl p-5 shadow-3xs hover:shadow-xs transition-all relative overflow-hidden text-left flex flex-col justify-between min-h-[220px] ${
                isWarning ? "border-rose-300" : ""
              }`}
            >
              {/* Category Header */}
              <div className="flex justify-between items-start">
                <div className="flex items-center gap-2.5">
                  <div className={`w-9.5 h-9.5 rounded-xl flex items-center justify-center border ${
                    isWarning 
                      ? "bg-rose-50 border-rose-100 text-rose-600" 
                      : isPendingAttention 
                        ? "bg-amber-50 border-amber-100 text-amber-600" 
                        : "bg-indigo-50/50 border-indigo-100/30 text-primary"
                  }`}>
                    <span className="material-symbols-outlined text-[18px]">{b.icon}</span>
                  </div>
                  <div>
                    <h5 className="font-display font-extrabold text-xs text-on-background leading-normal">
                      {b.category}
                    </h5>
                    <span className={`text-[9px] font-sans font-extrabold px-1.5 py-0.2 rounded uppercase ${
                      isWarning
                        ? "bg-rose-50 text-rose-600 font-black border border-rose-100"
                        : isPendingAttention
                          ? "bg-amber-50 text-amber-600 font-extrabold border border-amber-100"
                          : "bg-emerald-50 text-emerald-600 font-bold"
                    }`}>
                      {percent}% Used
                    </span>
                  </div>
                </div>

                {/* Circular Loader SVG progress tracker */}
                <div className="relative w-16 h-16 flex items-center justify-center">
                  <svg className="w-full h-full transform -rotate-90">
                    <circle
                      cx="32"
                      cy="32"
                      r={radius}
                      className="text-slate-100"
                      strokeWidth={stroke}
                      stroke="currentColor"
                      fill="transparent"
                    />
                    <circle
                      cx="32"
                      cy="32"
                      r={radius}
                      className={`${
                        percent >= 90 
                          ? "text-rose-500" 
                          : percent >= 75 
                            ? "text-amber-500" 
                            : "text-primary"
                      }`}
                      strokeWidth={stroke}
                      strokeDasharray={circum}
                      strokeDashoffset={strokeOffset}
                      strokeLinecap="round"
                      stroke="currentColor"
                      fill="transparent"
                    />
                  </svg>
                  <span className="absolute text-[10.5px] font-display font-black text-on-background">
                    {percent}%
                  </span>
                </div>
              </div>

              {/* Central Budget Figures */}
              <div className="my-4 space-y-1">
                {isEditing ? (
                  <div className="flex gap-2 items-center">
                    <input
                      type="number"
                      value={tempLimit}
                      onChange={(e) => setTempLimit(e.target.value)}
                      className="w-24 bg-surface-container border border-outline-variant/35 rounded-xl px-2 py-1 text-xs font-bold focus:outline-none"
                    />
                    <button
                      onClick={() => saveEditLimit(b.id)}
                      className="bg-primary text-white p-1 rounded-lg text-xs hover:brightness-110 cursor-pointer"
                    >
                      <span className="material-symbols-outlined text-[15px] font-extrabold">check</span>
                    </button>
                    <button
                      onClick={() => setEditingBudgetId(null)}
                      className="bg-slate-100 text-zinc-500 p-1 rounded-lg text-xs hover:bg-slate-200 cursor-pointer"
                    >
                      <span className="material-symbols-outlined text-[15px] font-extrabold">close</span>
                    </button>
                  </div>
                ) : (
                  <div className="flex items-baseline gap-1">
                    <span className="text-xl font-display font-extrabold text-on-background">
                      ${b.spent.toLocaleString("en-US", { minimumFractionDigits: 2 })}
                    </span>
                    <span className="text-[10px] text-zinc-400 font-semibold whitespace-nowrap">
                      of ${b.limit.toLocaleString("en-US", { minimumFractionDigits: 0 })} limit
                    </span>
                  </div>
                )}

                <div className="flex justify-between items-center text-[10px] font-bold text-zinc-400">
                  <span>Balance Remaining:</span>
                  <span className={b.spent >= b.limit ? "text-rose-600" : "text-emerald-500"}>
                    ${Math.max(0, b.limit - b.spent).toLocaleString("en-US", { minimumFractionDigits: 2 })} left
                  </span>
                </div>
              </div>

              {/* Action trigger */}
              <div className="pt-2.5 border-t border-outline-variant/10 text-right">
                <button
                  onClick={() => startEditLimit(b)}
                  className="text-[10px] font-extrabold text-primary hover:underline cursor-pointer flex items-center gap-1.5 justify-end"
                >
                  <span className="material-symbols-outlined text-[13px]">edit</span>
                  <span>Adjust Limit</span>
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Add budget Category Drawer */}
      {showAddBudgetModal && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-3xl max-w-sm w-full p-6 shadow-xl border border-outline-variant/10 text-left relative overflow-hidden animate-in fade-in zoom-in-95 duration-200">
            <div className="flex justify-between items-center mb-5">
              <h4 className="font-display font-extrabold text-on-background text-base">Track Category Budget</h4>
              <button
                onClick={() => setShowAddBudgetModal(false)}
                className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 flex items-center justify-center cursor-pointer text-zinc-500"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>

            <form onSubmit={handleCreateBudget} className="space-y-4">
              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                  Select Category
                </label>
                <select
                  value={selectedCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  {categoriesAvailable.length === 0 && <option value="">All categories already tracked</option>}
                  {categoriesAvailable.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                  Target Limit ($)
                </label>
                <input
                  type="number"
                  required
                  placeholder="e.g. 200"
                  value={newLimit}
                  onChange={(e) => setNewLimit(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setShowAddBudgetModal(false)}
                  className="w-1/2 bg-slate-100 hover:bg-slate-200 font-bold py-3 text-xs text-on-surface-variant cursor-pointer transition-all rounded-2xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="w-1/2 bg-primary text-white font-bold py-3 text-xs hover:brightness-105 cursor-pointer transition-all rounded-2xl shadow-sm"
                >
                  Confirm Track
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

    </div>
  );
}
