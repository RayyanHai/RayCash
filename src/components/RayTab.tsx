import React, { useState, useRef, useEffect } from "react";
import { ChatMessage, Transaction, Budget, UserProfile } from "../types";
import { prettyCategory, avatarFor } from "../lib/adapters";

interface RayTabProps {
  messages: ChatMessage[];
  onSendMessage: (text: string) => Promise<void>;
  isGenerating: boolean;
  transactions: Transaction[];
  budgets: Budget[];
  profile: UserProfile;
}

export default function RayTab({
  messages,
  onSendMessage,
  isGenerating,
  transactions,
  budgets,
  profile
}: RayTabProps) {
  const [showChat, setShowChat] = useState(false);
  const [purchaseName, setPurchaseName] = useState("");
  const [purchaseCost, setPurchaseCost] = useState("");
  const [purchaseCategory, setPurchaseCategory] = useState("");
  const [isPlanned, setIsPlanned] = useState(false);
  const [customQuestion, setCustomQuestion] = useState("");
  const [inputText, setInputText] = useState("");

  const chatBottomRef = useRef<HTMLDivElement | null>(null);

  // Set default category to first budget category if available
  useEffect(() => {
    if (budgets && budgets.length > 0 && !purchaseCategory) {
      setPurchaseCategory(budgets[0].category);
    }
  }, [budgets, purchaseCategory]);

  // Keep chat bottom visible when the chatbot view is opened or updated
  useEffect(() => {
    if (showChat) {
      chatBottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, isGenerating, showChat]);

  const handleClearSimulation = () => {
    setPurchaseName("");
    setPurchaseCost("");
    setIsPlanned(false);
    setCustomQuestion("");
  };

  const handlePlanSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!purchaseName.trim() || !purchaseCost.trim()) return;
    setIsPlanned(true);
  };

  const handleInitiateChat = (questionText: string) => {
    if (isGenerating) return;
    const cleanCost = parseFloat(purchaseCost) || 0;
    const formattedPrompt = `I am planning to buy an item: **${purchaseName}** costing **$${cleanCost.toFixed(2)}** classified under **${purchaseCategory}**. 
Here is my question: ${questionText}`;
    onSendMessage(formattedPrompt);
    setShowChat(true);
  };

  const handleSimpleChatSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || isGenerating) return;
    onSendMessage(inputText);
    setInputText("");
  };

  const handleChipClick = (chip: string) => {
    if (isGenerating) return;
    onSendMessage(chip);
    setShowChat(true);
  };

  // Simulated metrics for the planner
  const costNum = parseFloat(purchaseCost) || 0;
  const matchedBudget = budgets.find(b => b.category === purchaseCategory);
  const bLimit = matchedBudget ? matchedBudget.limit : 250;
  const bSpent = matchedBudget ? matchedBudget.spent : 0;
  const bRemainingBefore = bLimit - bSpent;
  const bRemainingAfter = bRemainingBefore - costNum;
  const bPercentBefore = Math.min(100, Math.max(0, (bSpent / bLimit) * 100));
  const bPercentAfter = Math.min(100, Math.max(0, ((bSpent + costNum) / bLimit) * 100));
  const isOverLimit = bRemainingAfter < 0;

  const suggestionChips = [
    "How much have I spent this month?",
    "What are my biggest expenses?",
    "Am I on track with my Food and Drink budget?",
    "What planned expenses do I have coming up?"
  ];

  // --- Insights derived from real synced data (no hardcoded figures) --------
  const now = Date.now();
  const realizedExpenses = transactions.filter(
    (t) => t.amount < 0 && (!t.timestamp || t.timestamp <= now)
  );
  const plannedExpenses = transactions.filter(
    (t) => t.amount < 0 && t.timestamp && t.timestamp > now
  );
  const realizedSpend = realizedExpenses.reduce((s, t) => s + Math.abs(t.amount), 0);
  const plannedTotal = plannedExpenses.reduce((s, t) => s + Math.abs(t.amount), 0);
  const nextPlanned = [...plannedExpenses].sort((a, b) => a.timestamp - b.timestamp)[0];
  const biggestExpense = [...realizedExpenses].sort((a, b) => a.amount - b.amount)[0];
  const budgetsByUse = [...budgets].sort(
    (a, b) => b.spent / (b.limit || 1) - a.spent / (a.limit || 1)
  );
  const topBudget = budgetsByUse[0];
  const topBudgetPct = topBudget ? Math.round((topBudget.spent / (topBudget.limit || 1)) * 100) : 0;
  const overBudgets = budgets.filter((b) => b.spent > b.limit);
  const hasInsights = transactions.length > 0 || budgets.length > 0;

  if (showChat) {
    return (
      <div id="ray-chatbot-page" className="glass-card rounded-3xl p-5 shadow-sm max-w-4xl mx-auto flex flex-col h-[650px] relative overflow-hidden text-left bg-white/95 transition-all duration-350">
        {/* Chatbot Header */}
        <div className="flex items-center justify-between border-b border-outline-variant/15 pb-4 mb-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setShowChat(false)}
              className="lg:hidden p-1 bg-surface-container rounded-xl hover:bg-surface-container-high transition-colors mr-1"
              id="chat-back-mobile"
            >
              <span className="material-symbols-outlined text-on-surface-variant block select-none">arrow_back</span>
            </button>
            <div className="w-10 h-10 bg-primary rounded-2xl flex items-center justify-center text-white shadow-md relative">
              <span className="material-symbols-outlined text-[20px] material-fill">smart_toy</span>
              <span className="absolute bottom-0 right-0 w-3 h-3 bg-emerald-400 border-2 border-white rounded-full"></span>
            </div>
            <div>
              <h4 className="font-display font-extrabold text-on-background text-sm flex items-center gap-2">
                <span>Ray Spend Coach</span>
                <span className="bg-primary-fixed text-primary px-1.5 py-0.5 rounded-full text-[8.5px] font-bold uppercase tracking-wider scale-90">
                  Live
                </span>
              </h4>
              <p className="text-[10px] text-zinc-400 font-semibold uppercase tracking-wider leading-none">
                {profile.fullName.split(" ")[0]}'s Personal Smart Assistant
              </p>
            </div>
          </div>

          <button
            onClick={() => setShowChat(false)}
            className="hidden lg:flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-zinc-700 text-xs font-semibold rounded-xl cursor-pointer transition-colors"
            id="chat-back-desktop"
          >
            <span className="material-symbols-outlined text-[16px]">arrow_back</span>
            <span>Back to Insights & Planning</span>
          </button>
        </div>

        {/* Messages stream */}
        <div className="flex-1 overflow-y-auto pr-2 space-y-5 custom-scrollbar pb-6">
          {messages.map((item) => {
            const isRay = item.sender === "ray";
            return (
              <div
                key={item.id}
                className={`flex items-start gap-3 max-w-[85%] ${
                  isRay ? "mr-auto text-left" : "ml-auto flex-row-reverse text-right"
                }`}
              >
                {isRay ? (
                  <div className="w-8 h-8 rounded-xl bg-slate-100 flex items-center justify-center text-primary border border-outline-variant/10 shadow-3xs flex-shrink-0">
                    <span className="material-symbols-outlined text-[16px]">smart_toy</span>
                  </div>
                ) : (
                  <img
                    src={profile.avatar || avatarFor(profile.fullName)}
                    alt={profile.fullName}
                    referrerPolicy="no-referrer"
                    className="w-8 h-8 rounded-xl object-cover shadow-3xs border border-outline-variant/10 flex-shrink-0"
                  />
                )}

                <div className="space-y-3">
                  <div
                    className={`p-3.5 rounded-2xl text-xs sm:text-sm leading-relaxed ${
                      isRay
                        ? "bg-surface-container text-on-background rounded-tl-sm border border-outline-variant/10"
                        : "bg-primary text-white rounded-tr-sm shadow-sm"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{item.text}</p>
                  </div>

                  {isRay && item.dataImpact && (
                    <div className="p-4 bg-slate-50 border border-outline-variant/35 rounded-2xl text-xs space-y-3 text-left w-full sm:w-[320px] shadow-sm">
                      <div className="flex justify-between items-center border-b border-outline-variant/20 pb-2">
                        <div className="flex items-center gap-2">
                          <span className="material-symbols-outlined text-primary text-[16px] material-fill">
                            analytics
                          </span>
                          <span className="font-display font-extrabold text-on-background text-[11px]">
                            Simulated Budget Analysis
                          </span>
                        </div>
                        <span className={`text-[9px] font-sans font-extrabold uppercase px-1.5 py-0.5 rounded ${
                          item.dataImpact.isNegative 
                            ? "bg-rose-50 text-rose-600 border border-rose-100" 
                            : "bg-teal-50 text-teal-600 border border-teal-100"
                        }`}>
                          {item.dataImpact.isNegative ? "Warning" : "Approved"}
                        </span>
                      </div>

                      <div className="grid grid-cols-2 gap-2 text-left py-1">
                        <div>
                          <p className="text-[9px] text-zinc-400 font-bold uppercase tracking-wide">Category</p>
                          <p className="font-bold text-on-background">{item.dataImpact.budgetCategory}</p>
                        </div>
                        <div>
                          <p className="text-[9px] text-zinc-400 font-bold uppercase tracking-wide">Impact Level</p>
                          <p className={`font-mono font-black ${item.dataImpact.isNegative ? "text-rose-600" : "text-primary"}`}>
                            {item.dataImpact.impactLabel}
                          </p>
                        </div>
                      </div>

                      <div className="p-2.5 bg-white rounded-xl border border-outline-variant/15 text-[11px]">
                        <p className="text-[9px] text-zinc-400 font-semibold mb-0.5">Projected Wallet Remaining</p>
                        <p className="font-display font-black text-on-background text-xs">
                          ${item.dataImpact.projectedBalance.toLocaleString("en-US", { minimumFractionDigits: 2 })}
                        </p>
                      </div>

                      <div className="flex gap-2 items-start text-[11px] text-zinc-600 pt-1 leading-normal">
                        <span className={`material-symbols-outlined text-[15px] ${item.dataImpact.isNegative ? "text-rose-500" : "text-emerald-500"}`}>
                          {item.dataImpact.isNegative ? "report" : "check_circle"}
                        </span>
                        <p className="font-medium">{item.dataImpact.verdict}</p>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          {isGenerating && (
            <div className="flex items-start gap-3 max-w-[80%] mr-auto text-left">
              <div className="w-8 h-8 rounded-xl bg-slate-100 flex items-center justify-center text-primary border border-outline-variant/10 shadow-3xs flex-shrink-0 animate-spin">
                <span className="material-symbols-outlined text-[16px]">progress_activity</span>
              </div>
              <div className="p-3 bg-slate-50 border border-outline-variant/15 rounded-2xl rounded-tl-sm text-xs text-on-surface-variant flex items-center gap-2">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-primary"></span>
                </span>
                <span className="font-medium animate-pulse">Ray is compiling plan simulations...</span>
              </div>
            </div>
          )}

          <div ref={chatBottomRef} />
        </div>

        {/* Suggestion Chips */}
        {messages.length < 6 && (
          <div className="mb-3">
            <p className="text-[9px] font-sans font-bold text-zinc-400 uppercase tracking-wider mb-1.5">
              Suggest Insights deep dives:
            </p>
            <div className="flex flex-wrap gap-1.5">
              {suggestionChips.map((chip, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => handleChipClick(chip)}
                  disabled={isGenerating}
                  className="bg-surface-container hover:bg-surface-container-high text-on-surface-variant hover:text-on-surface text-[11px] font-semibold py-1 px-2.5 rounded-xl border border-outline-variant/10 transition-all cursor-pointer active:scale-95 disabled:opacity-50"
                >
                  {chip}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Real-time input tool */}
        <form onSubmit={handleSimpleChatSubmit} className="relative mt-2 flex items-center gap-2">
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder={isGenerating ? "Ray is generating advice..." : "Ask Ray custom budget scenarios or alternatives..."}
            disabled={isGenerating}
            className="w-full bg-surface-container border border-outline-variant/15 text-xs sm:text-sm"
            style={{
              borderRadius: "16px",
              padding: "14px 44px 14px 14px",
              outline: "none",
            }}
          />
          <button
            type="submit"
            disabled={!inputText.trim() || isGenerating}
            className="w-9 h-9 bg-primary text-white rounded-xl flex items-center justify-center hover:brightness-110 active:scale-95 transition-all disabled:opacity-40 cursor-pointer absolute right-1.5 top-1/2 -translate-y-1/2 shadow"
          >
            <span className="material-symbols-outlined text-[16px]">arrow_upward</span>
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto space-y-6 animate-in fade-in duration-300">
      {/* Top Banner with Direct Chat Invitation Option */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center bg-white border border-outline-variant/15 p-5 rounded-3xl shadow-3xs gap-4 text-left">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-primary/10 text-primary rounded-2xl flex items-center justify-center">
            <span className="material-symbols-outlined text-[20px] material-fill">smart_toy</span>
          </div>
          <div>
            <h4 className="font-display font-extrabold text-on-background text-[15px]">
              Meet Ray Spend Coach
            </h4>
            <p className="text-[12px] text-zinc-400">
              Personal intelligence specialized in student budget planning.
            </p>
          </div>
        </div>

        <button
          onClick={() => setShowChat(true)}
          className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-2xl text-xs font-bold shadow-sm shadow-primary/25 cursor-pointer hover:shadow-md transition-all duration-200"
          id="btn-open-chatbot"
        >
          <span className="material-symbols-outlined text-xs material-fill">forum</span>
          <span>Start Live Consultation</span>
          {messages.length > 1 && (
            <span className="bg-white/25 text-white px-1.5 py-0.5 rounded-full text-[9px] font-bold">
              {messages.length - 1} active
            </span>
          )}
        </button>
      </div>

      {/* Main Two Column Dashboard View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 text-left">
        
        {/* LEFT COLUMN: Ray's Insights (7 cols) */}
        <div className="lg:col-span-7 space-y-6">
          <div className="bg-white border border-outline-variant/15 p-6 rounded-3xl shadow-sm space-y-6">
            <div className="flex items-center justify-between border-b border-outline-variant/10 pb-3">
              <h3 className="font-display font-black text-on-background text-base flex items-center gap-2">
                <span className="material-symbols-outlined text-primary text-[20px]">lightbulb</span>
                <span>Ray's Insights</span>
              </h3>
              <span className="text-[10px] uppercase font-bold text-zinc-400 tracking-wider">
                Refreshed Just Now
              </span>
            </div>

            {/* Recent Insights — derived from real synced data */}
            <div className="space-y-4">
              <h5 className="text-[11px] font-black text-zinc-400 uppercase tracking-widest flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 bg-rose-500 rounded-full animate-pulse"></span>
                <span>Recent Spotlights</span>
              </h5>

              <div className="space-y-3">
                {!hasInsights && (
                  <div className="p-4 rounded-2xl bg-slate-50 border border-outline-variant/15 text-xs text-zinc-500 leading-relaxed">
                    No activity yet. Connect a bank in <strong className="text-zinc-700">Settings</strong> and sync, or add a budget — Ray's spotlights are generated from your real transactions.
                  </div>
                )}

                {overBudgets.length > 0 ? (
                  <div className="p-4 rounded-2xl bg-rose-50/40 border border-rose-100/50 hover:bg-rose-50 transition-colors leading-relaxed">
                    <div className="flex justify-between items-start mb-2">
                      <span className="font-display font-extrabold text-[12.5px] text-rose-950 flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-[16px] text-rose-600">warning</span>
                        Over budget
                      </span>
                      <span className="bg-rose-100 text-rose-700 text-[9.5px] font-bold px-1.5 py-0.5 rounded-md">⚠️ Action</span>
                    </div>
                    <p className="text-xs text-rose-900 font-medium">
                      You're over your limit in <strong className="font-extrabold text-rose-800">{overBudgets.map((b) => prettyCategory(b.category)).join(", ")}</strong>. Consider trimming spend here before the period closes.
                    </p>
                  </div>
                ) : topBudget ? (
                  <div className="p-4 rounded-2xl bg-amber-50/30 border border-amber-100/50 hover:bg-amber-50/50 transition-colors leading-relaxed">
                    <div className="flex justify-between items-start mb-2">
                      <span className="font-display font-extrabold text-[12.5px] text-amber-950 flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-[16px] text-amber-600">monitoring</span>
                        Top budget: {prettyCategory(topBudget.category)}
                      </span>
                      <span className="bg-amber-100 text-amber-700 text-[9.5px] font-bold px-1.5 py-0.5 rounded-md">{topBudgetPct}% used</span>
                    </div>
                    <p className="text-xs text-amber-900 font-medium">
                      You've spent <strong className="font-extrabold text-amber-800">${topBudget.spent.toFixed(2)}</strong> of your ${topBudget.limit.toFixed(2)} {prettyCategory(topBudget.category)} limit this period.
                    </p>
                  </div>
                ) : null}

                {biggestExpense && (
                  <div className="p-4 rounded-2xl bg-slate-50 border border-outline-variant/15 hover:bg-slate-100/60 transition-colors leading-relaxed">
                    <div className="flex justify-between items-start mb-2">
                      <span className="font-display font-extrabold text-[12.5px] text-zinc-800 flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-[16px] text-zinc-500">receipt_long</span>
                        Largest expense
                      </span>
                      <span className="bg-slate-200 text-zinc-600 text-[9.5px] font-bold px-1.5 py-0.5 rounded-md">{biggestExpense.date}</span>
                    </div>
                    <p className="text-xs text-zinc-600 font-medium">
                      <strong className="font-extrabold text-zinc-800">{biggestExpense.description}</strong> — ${Math.abs(biggestExpense.amount).toFixed(2)} in {prettyCategory(biggestExpense.category)}.
                    </p>
                  </div>
                )}
              </div>
            </div>

            {/* Horizon — real term spend + planned/future expenses */}
            <div className="space-y-4 pt-2">
              <h5 className="text-[11px] font-black text-zinc-400 uppercase tracking-widest flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 bg-primary rounded-full"></span>
                <span>Projections &amp; Horizon Plan</span>
              </h5>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* Term spend so far */}
                <div className="p-4 rounded-2xl border border-outline-variant/15 bg-slate-50/80 space-y-2">
                  <p className="font-display font-black text-zinc-800 text-[11.5px] flex items-center gap-1.5">
                    <span className="material-symbols-outlined text-[15px] text-teal-600">calendar_today</span>
                    Spend so far
                  </p>
                  <p className="text-xs text-zinc-500 leading-normal">
                    You've spent <strong className="text-zinc-700">${realizedSpend.toFixed(2)}</strong> across {realizedExpenses.length} recorded {realizedExpenses.length === 1 ? "expense" : "expenses"}.
                  </p>
                </div>

                {/* Planned / future expenses */}
                <div className="p-4 rounded-2xl border border-outline-variant/15 bg-slate-50/80 space-y-2">
                  <p className="font-display font-black text-zinc-800 text-[11.5px] flex items-center gap-1.5">
                    <span className="material-symbols-outlined text-[15px] text-primary">account_balance_wallet</span>
                    Planned ahead
                  </p>
                  <p className="text-xs text-zinc-500 leading-normal">
                    {plannedTotal > 0 ? (
                      <>
                        <strong className="text-zinc-700">${plannedTotal.toFixed(2)}</strong> in planned expenses
                        {nextPlanned ? <> — next: {nextPlanned.description} on {nextPlanned.date}</> : null}. Tracked, not yet counted as spent.
                      </>
                    ) : (
                      <>No planned/future expenses logged. Add one from <strong className="text-zinc-700">Transactions → Add Custom Entry</strong> with a future date.</>
                    )}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Interactive Plan a Purchase Form (5 cols) */}
        <div className="lg:col-span-5">
          <div className="bg-white border border-outline-variant/15 p-6 rounded-3xl shadow-sm space-y-5 flex flex-col h-full justify-between">
            {!isPlanned ? (
              /* FORM STATE */
              <div className="space-y-4">
                <div className="border-b border-outline-variant/10 pb-3">
                  <h3 className="font-display font-black text-on-background text-base flex items-center gap-2">
                    <span className="material-symbols-outlined text-primary text-[20px]">insights</span>
                    <span>Plan a Purchase</span>
                  </h3>
                  <p className="text-xs text-zinc-400 mt-1">
                    Simulate how an upcoming university expense affects your active category limitations.
                  </p>
                </div>

                <form onSubmit={handlePlanSubmit} className="space-y-4 text-left">
                  <div>
                    <label className="text-[10px] font-sans font-bold text-zinc-500 uppercase tracking-widest block mb-1">
                      Purchase Name
                    </label>
                    <input
                      type="text"
                      required
                      placeholder="e.g. Microbiology textbook, lab kit..."
                      value={purchaseName}
                      onChange={(e) => setPurchaseName(e.target.value)}
                      className="w-full bg-slate-50 border border-outline-variant/15 rounded-xl p-3 text-xs focus:ring-1 focus:ring-primary focus:bg-white outline-none"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-[10px] font-sans font-bold text-zinc-500 uppercase tracking-widest block mb-1">
                        Amount ($)
                      </label>
                      <input
                        type="number"
                        min="1"
                        step="0.01"
                        required
                        placeholder="e.g. 120"
                        value={purchaseCost}
                        onChange={(e) => setPurchaseCost(e.target.value)}
                        className="w-full bg-slate-50 border border-outline-variant/15 rounded-xl p-3 text-xs font-mono focus:ring-1 focus:ring-primary focus:bg-white outline-none"
                      />
                    </div>

                    <div>
                      <label className="text-[10px] font-sans font-bold text-zinc-500 uppercase tracking-widest block mb-1">
                        Category
                      </label>
                      <select
                        value={purchaseCategory}
                        onChange={(e) => setPurchaseCategory(e.target.value)}
                        className="w-full bg-slate-50 border border-outline-variant/15 rounded-xl p-3 text-xs focus:ring-1 focus:ring-primary focus:bg-white outline-none"
                      >
                        {budgets.map((b) => (
                          <option key={b.id} value={b.category}>
                            {b.category}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <button
                    type="submit"
                    className="w-full bg-slate-900 hover:bg-black text-white py-3 rounded-2xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 cursor-pointer active:scale-[0.99] shadow"
                    id="btn-simulate"
                  >
                    <span className="material-symbols-outlined text-xs">calculate</span>
                    <span>Simulate Repercussions</span>
                  </button>
                </form>
              </div>
            ) : (
              /* RESULTS & PROMPT STATE */
              <div className="space-y-5 animate-in fade-in zoom-in-95 duration-200">
                <div className="border-b border-outline-variant/10 pb-3 flex justify-between items-center">
                  <div>
                    <h3 className="font-display font-black text-on-background text-base flex items-center gap-1.5">
                      <span className="material-symbols-outlined text-teal-600 text-[20px] select-none">query_stats</span>
                      <span>Simulation Output</span>
                    </h3>
                    <p className="text-xs text-zinc-400 mt-0.5">
                      Target: {purchaseName}
                    </p>
                  </div>
                  <button
                    onClick={handleClearSimulation}
                    className="text-[10px] text-zinc-500 hover:text-zinc-800 bg-slate-100 hover:bg-slate-200 px-2 py-1 rounded-md font-bold cursor-pointer transition-all"
                  >
                    Clear
                  </button>
                </div>

                {/* Analysis Indicators */}
                <div className="p-4 bg-slate-50/80 rounded-2xl border border-outline-variant/15 space-y-3.5">
                  <div className="flex justify-between items-center text-xs">
                    <div>
                      <p className="text-[9px] text-zinc-400 font-bold uppercase tracking-wider">Estimated Cost</p>
                      <p className="text-sm font-mono font-black text-zinc-900">${costNum.toFixed(2)}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-[9px] text-zinc-400 font-bold uppercase tracking-wider">Affiliation Category</p>
                      <p className="text-xs font-bold text-zinc-700">{purchaseCategory}</p>
                    </div>
                  </div>

                  {/* Range Progress bar */}
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-[11px] font-bold text-zinc-400">
                      <span>Before (${bSpent.toFixed(0)})</span>
                      <span>Limit (${bLimit.toFixed(0)})</span>
                    </div>
                    <div className="w-full bg-slate-200 h-3 rounded-full overflow-hidden relative">
                      <div
                        className="bg-zinc-400 h-full rounded-full transition-all duration-300 absolute left-0 top-0"
                        style={{ width: `${bPercentBefore}%` }}
                      ></div>
                      <div
                        className={`${isOverLimit ? "bg-rose-500 animate-pulse" : "bg-teal-500"} h-full rounded-full transition-all duration-300 absolute left-0 top-0`}
                        style={{ width: `${bPercentAfter}%` }}
                      ></div>
                    </div>
                  </div>

                  <div className="pt-2 border-t border-dashed border-outline-variant/25 flex justify-between items-center text-xs">
                    <span className="font-semibold text-zinc-500">Post-Purchase Remaining:</span>
                    <span className={`font-mono font-black ${isOverLimit ? "text-rose-600" : "text-emerald-600"}`}>
                      ${bRemainingAfter.toFixed(2)}
                    </span>
                  </div>

                  {/* Diagnostic Alert Box */}
                  <div className={`p-3 rounded-xl border flex items-start gap-2 text-[11px] ${
                    isOverLimit
                      ? "bg-rose-50 text-rose-800 border-rose-100"
                      : "bg-teal-50 text-teal-800 border-teal-100"
                  }`}>
                    <span className="material-symbols-outlined text-[15px] flex-shrink-0 mt-0.5">
                      {isOverLimit ? "error" : "check_circle"}
                    </span>
                    <p className="leading-tight">
                      {isOverLimit
                        ? `This purchase exceeds your ${purchaseCategory} allowance cap by $${Math.abs(bRemainingAfter).toFixed(2)}. This limits flexibility.`
                        : `Comfortably safe! You will retain a healthy surplus of $${bRemainingAfter.toFixed(2)} inside your ${purchaseCategory} limit.`}
                    </p>
                  </div>
                </div>

                {/* Question Prompts - Sends User to the Chatbot page */}
                <div className="space-y-3.5 pt-1 text-left">
                  <div className="bg-primary/5 rounded-2xl p-4 border border-primary/10">
                    <p className="text-[12px] font-display font-black text-primary mb-1">
                      💡 Discuss Alternatives with Ray
                    </p>
                    <p className="text-[11px] text-zinc-500 leading-normal">
                      Initiate a Chat session with your AI coach to analyze trade-offs. Select below to ask:
                    </p>
                  </div>

                  <div className="space-y-1.5 pb-1">
                    <button
                      onClick={() => handleInitiateChat(`How can I adjust other categories to budget for this item safely?`)}
                      className="w-full text-left bg-slate-50 hover:bg-slate-100 border border-outline-variant/10 hover:border-outline-variant/30 text-[11.5px] font-semibold p-2.5 rounded-xl transition-all block text-zinc-800 cursor-pointer active:scale-[0.99]"
                    >
                      "How can I adjust other categories to budget for this item safely?"
                    </button>
                    <button
                      onClick={() => handleInitiateChat(`Will buying this now risk low-balance alerts during my upcoming rent week?`)}
                      className="w-full text-left bg-slate-50 hover:bg-slate-100 border border-outline-variant/10 hover:border-outline-variant/30 text-[11.5px] font-semibold p-2.5 rounded-xl transition-all block text-zinc-800 cursor-pointer active:scale-[0.99]"
                    >
                      "Will buying this now risk low-balance alerts during my upcoming rent week?"
                    </button>
                  </div>

                  {/* Inline custom question entry */}
                  <div className="space-y-1.5 pt-1">
                    <label className="text-[10px] font-sans font-bold text-zinc-400 uppercase tracking-widest block">
                      Or Ask a Custom Question
                    </label>
                    <div className="relative flex items-center">
                      <input
                        type="text"
                        placeholder="e.g. Can I offset this by cutting coffees?"
                        value={customQuestion}
                        onChange={(e) => setCustomQuestion(e.target.value)}
                        className="w-full bg-slate-50 border border-outline-variant/15 rounded-xl p-3 text-xs pr-12 outline-none focus:bg-white focus:ring-1 focus:ring-primary"
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && customQuestion.trim()) {
                            handleInitiateChat(customQuestion);
                          }
                        }}
                      />
                      <button
                        onClick={() => {
                          if (customQuestion.trim()) {
                            handleInitiateChat(customQuestion);
                          }
                        }}
                        disabled={!customQuestion.trim()}
                        className="absolute right-1 w-8 h-8 rounded-lg bg-slate-900 hover:bg-black text-white flex items-center justify-center cursor-pointer transition-all disabled:opacity-30"
                      >
                        <span className="material-symbols-outlined text-[15px]">send</span>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Coach Quote footer indicator */}
            <div className="hidden lg:flex items-center gap-2 text-[10.5px] text-zinc-400 bg-slate-50/50 p-2.5 rounded-2xl border border-outline-variant/5">
              <span className="material-symbols-outlined text-[14px]">info</span>
              <p>Simulations calculate actual margin limits using current balances.</p>
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
