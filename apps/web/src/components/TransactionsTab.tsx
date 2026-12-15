import React, { useState } from "react";
import { Transaction } from "../types";

interface TransactionsTabProps {
  transactions: Transaction[];
  onAddTransaction: (newVal: Transaction) => void;
  onDeleteTransaction: (id: string) => void;
  searchTerm: string;
  setSearchTerm: (term: string) => void;
  /** Real category strings (from synced data + budgets) for the pickers. */
  categories?: string[];
}

// Fallback list when the account has no data yet.
export const CATEGORIES = [
  "Food & Groceries",
  "Cafe & Restaurants",
  "Health & Beauty",
  "Traveling",
  "Supplies",
  "Transport",
  "Rent",
  "Income"
];

const todayISO = () => new Date().toISOString().slice(0, 10);

export default function TransactionsTab({
  transactions,
  onAddTransaction,
  onDeleteTransaction,
  searchTerm,
  setSearchTerm,
  categories
}: TransactionsTabProps) {
  // Drive the pickers from real categories so manual entries share the same
  // join keys as synced transactions and budgets. "Income" is always offered.
  const categoryOptions = Array.from(
    new Set([...(categories && categories.length ? categories : CATEGORIES), "Income"])
  );

  const [selectedCategory, setSelectedCategory] = useState<string>("All");
  const [selectedType, setSelectedType] = useState<"All" | "Expenses" | "Income">("All");

  // New transaction modal inputs
  const [showAddForm, setShowAddForm] = useState(false);
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState(categoryOptions[0]);
  const [date, setDate] = useState(todayISO());
  const [status, setStatus] = useState<'Paid' | 'Pending'>("Paid");

  // Get icons matching category
  const getCategoryIcon = (cat: string) => {
    switch (cat) {
      case "Food & Groceries": return "shopping_cart";
      case "Cafe & Restaurants": return "coffee";
      case "Health & Beauty": return "spa";
      case "Traveling": return "flight";
      case "Supplies": return "menu_book";
      case "Transport": return "local_taxi";
      case "Rent": return "home";
      case "Income": return "work";
      default: return "payments";
    }
  };

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!description.trim() || !amount.trim()) return;

    const numAmt = parseFloat(amount);
    if (isNaN(numAmt)) return;

    // Make expenses negative by default, income positive
    const isIncome = category === "Income";
    const finalAmount = isIncome ? Math.abs(numAmt) : -Math.abs(numAmt);

    // Future-dated entries are planned, so mark them Pending automatically.
    const isFuture = date > todayISO();
    const effectiveStatus: "Paid" | "Pending" = isFuture ? "Pending" : status;

    const newTx: Transaction = {
      id: "t_" + Date.now(),
      date,
      timestamp: new Date(date + "T12:00:00").getTime(),
      description: description.trim(),
      category,
      amount: finalAmount,
      status: effectiveStatus,
      icon: getCategoryIcon(category)
    };

    onAddTransaction(newTx);

    // Clear form
    setDescription("");
    setAmount("");
    setCategory(categoryOptions[0]);
    setDate(todayISO());
    setStatus("Paid");
    setShowAddForm(false);
  };

  // Filter transactions based on Search term, Type, and Category
  const filteredTransactions = transactions.filter((t) => {
    const matchesSearch = t.description.toLowerCase().includes(searchTerm.toLowerCase()) || 
                          t.category.toLowerCase().includes(searchTerm.toLowerCase());
    
    const matchesCategory = selectedCategory === "All" || t.category === selectedCategory;
    
    let matchesType = true;
    if (selectedType === "Expenses") {
      matchesType = t.amount < 0;
    } else if (selectedType === "Income") {
      matchesType = t.amount > 0;
    }

    return matchesSearch && matchesCategory && matchesType;
  });

  return (
    <div className="space-y-6">
      
      {/* Header and Add transaction Button */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-5 rounded-3xl border border-outline-variant/10 shadow-3xs">
        <div className="text-left">
          <h3 className="font-display font-extrabold text-on-background text-lg leading-snug">
            Transaction Ledger List
          </h3>
          <p className="text-xs text-on-surface-variant font-medium">
            Showing {filteredTransactions.length} of {transactions.length} total entries
          </p>
        </div>

        <button
          onClick={() => setShowAddForm(true)}
          className="flex items-center gap-2 bg-primary text-white font-sans font-bold px-5 py-3 rounded-2xl hover:brightness-105 active:scale-95 transition-all text-sm cursor-pointer shadow-md shadow-primary/10"
        >
          <span className="material-symbols-outlined font-extrabold text-[18px]">add</span>
          <span>Add Custom Entry</span>
        </button>
      </div>

      {/* Transaction Add Form Modal Modal drawer */}
      {showAddForm && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-xl border border-outline-variant/10 text-left relative overflow-hidden animate-in fade-in zoom-in-95 duration-200">
            <div className="flex justify-between items-center mb-5">
              <h4 className="font-display font-extrabold text-on-background text-lg">Add Ledger Transaction</h4>
              <button
                onClick={() => setShowAddForm(false)}
                className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 flex items-center justify-center cursor-pointer text-zinc-500"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>

            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                  Item Description
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Campus Brew Coffee, Textbook Store"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary focus:border-primary"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                    Amount ($)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    required
                    min="0.01"
                    placeholder="e.g. 14.50"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>

                <div>
                  <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                    Category
                  </label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {categoryOptions.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                  Date <span className="text-zinc-400 normal-case font-medium">(future date = planned expense)</span>
                </label>
                <input
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                  Status
                </label>
                <div className="flex gap-4">
                  <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
                    <input
                      type="radio"
                      name="status"
                      checked={status === "Paid"}
                      onChange={() => setStatus("Paid")}
                      className="accent-primary"
                    />
                    <span>Paid</span>
                  </label>
                  <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
                    <input
                      type="radio"
                      name="status"
                      checked={status === "Pending"}
                      onChange={() => setStatus("Pending")}
                      className="accent-primary"
                    />
                    <span>Pending</span>
                  </label>
                </div>
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setShowAddForm(false)}
                  className="w-1/2 bg-slate-100 hover:bg-slate-200 font-bold py-3.5 rounded-2xl text-xs text-on-surface-variant cursor-pointer transition-all active:scale-98"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="w-1/2 bg-primary text-white font-bold py-3.5 rounded-2xl text-xs hover:brightness-105 cursor-pointer transition-all active:scale-98 shadow-sm"
                >
                  Confirm Entry
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Interactive Filter panel on the ledger */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Filter Tab Type (All, Expenses, Income) */}
        <div className="bg-white p-3.5 rounded-3xl border border-outline-variant/10 flex gap-1 shadow-3xs">
          {(["All", "Expenses", "Income"] as const).map((type) => (
            <button
              key={type}
              onClick={() => setSelectedType(type)}
              className={`flex-1 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                selectedType === type
                  ? "bg-primary-container text-on-primary-container"
                  : "text-on-surface-variant hover:text-on-surface hover:bg-slate-50"
              }`}
            >
              {type}
            </button>
          ))}
        </div>

        {/* Filter Category Dropdown */}
        <div className="bg-white p-3 rounded-3xl border border-outline-variant/10 flex items-center justify-between shadow-3xs px-4">
          <span className="text-xs font-bold text-on-surface-variant">Category:</span>
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="bg-transparent border-none text-xs font-bold text-primary focus:outline-none cursor-pointer"
          >
            <option value="All">All Categories</option>
            {categoryOptions.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>

        {/* Search Input inline info helper */}
        <div className="bg-white p-3 rounded-3xl border border-outline-variant/10 flex items-center justify-between shadow-3xs px-4">
          <span className="text-xs font-bold text-on-surface-variant">Active Entries:</span>
          <span className="text-xs font-mono font-bold text-teal-600 bg-teal-50 px-2.5 py-1 rounded-full">
            {filteredTransactions.length} items
          </span>
        </div>
      </div>

      {/* Transaction Table / List Ledger */}
      <div className="glass-card rounded-3xl overflow-hidden shadow-sm">
        {filteredTransactions.length === 0 ? (
          <div className="p-12 text-center text-zinc-400">
            <span className="material-symbols-outlined text-[48px] text-zinc-300 mb-3 block">search_off</span>
            <p className="font-bold text-sm text-on-background">No Transactions Found</p>
            <p className="text-xs text-on-surface-variant leading-relaxed">
              Try modifying your search queries or adding a custom entry above.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-surface-container border-b border-outline-variant/15 text-on-surface-variant uppercase tracking-wider font-extrabold text-[10.5px]">
                  <th className="py-4.5 px-6">Description</th>
                  <th className="py-4.5 px-3">Category</th>
                  <th className="py-4.5 px-3">Date</th>
                  <th className="py-4.5 px-3">Status</th>
                  <th className="py-4.5 px-3 text-right">Amount</th>
                  <th className="py-4.5 px-6 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/10 bg-white">
                {filteredTransactions.map((t) => {
                  const isExpense = t.amount < 0;
                  return (
                    <tr key={t.id} className="hover:bg-slate-50/50 transition-all">
                      {/* Description */}
                      <td className="py-4.5 px-6">
                        <div className="flex items-center gap-3.5">
                          <div className={`w-9.5 h-9.5 rounded-xl flex items-center justify-center border text-[18px] ${
                            !isExpense
                              ? "bg-emerald-50 border-emerald-100 text-emerald-600"
                              : "bg-slate-50 border-outline-variant/10 text-on-surface-variant"
                          }`}>
                            <span className="material-symbols-outlined">{t.icon}</span>
                          </div>
                          <div>
                            <p className="font-bold text-on-background">{t.description}</p>
                            <p className="text-[10px] text-zinc-400 font-mono">ID: {t.id}</p>
                          </div>
                        </div>
                      </td>

                      {/* Category Badge */}
                      <td className="py-4.5 px-3">
                        <span className="px-2.5 py-1 rounded-full text-[10px] font-bold uppercase bg-surface-container text-on-surface-variant">
                          {t.category}
                        </span>
                      </td>

                      {/* Date */}
                      <td className="py-4.5 px-3 text-on-surface-variant font-medium">
                        {t.date}
                      </td>

                      {/* Status */}
                      <td className="py-4.5 px-3">
                        <span className={`px-2.5 py-0.5 rounded-full text-[9.5px] font-bold uppercase ${
                          t.status === "Paid"
                            ? "bg-slate-100 text-zinc-600 font-extrabold"
                            : "bg-amber-50 text-amber-600 border border-amber-100"
                        }`}>
                          {t.status}
                        </span>
                      </td>

                      {/* Amount */}
                      <td className="py-4.5 px-3 text-right">
                        <span className={`font-display font-black text-[13px] ${isExpense ? "text-on-background" : "text-emerald-600"}`}>
                          {isExpense ? "-" : "+"}${Math.abs(t.amount).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                        </span>
                      </td>

                      {/* Action */}
                      <td className="py-4.5 px-6 text-center">
                        <button
                          onClick={() => onDeleteTransaction(t.id)}
                          className="w-8 h-8 rounded-full hover:bg-rose-50 text-rose-500 flex items-center justify-center transition-all cursor-pointer shadow-xs border border-transparent hover:border-rose-100"
                        >
                          <span className="material-symbols-outlined text-[16px]">delete</span>
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

    </div>
  );
}
