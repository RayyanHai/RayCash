import React, { useState, useEffect, useCallback } from "react";
import Sidebar from "./components/Sidebar";
import Header from "./components/Header";
import OverviewTab from "./components/OverviewTab";
import TransactionsTab from "./components/TransactionsTab";
import BudgetingTab from "./components/BudgetingTab";
import ReportsTab from "./components/ReportsTab";
import RayTab from "./components/RayTab";
import SettingsTab from "./components/SettingsTab";

import {
  UserProfile,
  ConnectedAccount,
  Budget,
  Transaction,
  RayConfig,
  NotificationPreferences,
  ChatMessage,
} from "./types";

import { INITIAL_PROFILE, INITIAL_RAY_CONFIG, INITIAL_NOTIFICATION_PREFS } from "./data";

import * as api from "./lib/api";
import { adaptTransaction, adaptBudget, adaptItem, deriveCategories } from "./lib/adapters";
import { getStoredIdentity, saveIdentity, clearIdentity, type Identity } from "./lib/identity";

const GREETING: ChatMessage = {
  id: "greet",
  sender: "ray",
  text: `Hey! I'm Ray, your AI Spend Coach. 🎓 I'm wired into your real RayCash account — your linked banks, synced transactions, budgets, and goals.

Ask me anything: "How much did I spend this month?", "Am I on track with my budgets?", or plan a purchase to see the impact.`,
  timestamp: Date.now(),
};

export default function App() {
  const [identity, setIdentity] = useState<Identity | null>(() => getStoredIdentity());
  const [authError, setAuthError] = useState("");
  const [authRetry, setAuthRetry] = useState(0);

  const [currentTab, setCurrentTab] = useState("dashboard");
  const [searchTerm, setSearchTerm] = useState("");

  // Server-sourced data (adapted to the design's component shapes)
  const [accounts, setAccounts] = useState<ConnectedAccount[]>([]);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [goals, setGoals] = useState<api.BGoalStatus[]>([]);
  const [recurring, setRecurring] = useState<api.BRecurringCandidate[]>([]);
  const [loadError, setLoadError] = useState("");

  // Local cosmetic prefs (no backend equivalent — persisted locally)
  const [profile, setProfile] = useState<UserProfile>(() => {
    const saved = localStorage.getItem("ray_profile");
    return saved ? JSON.parse(saved) : INITIAL_PROFILE;
  });
  const [rayConfig, setRayConfig] = useState<RayConfig>(() => {
    const saved = localStorage.getItem("ray_config");
    return saved ? JSON.parse(saved) : INITIAL_RAY_CONFIG;
  });
  const [notificationPrefs, setNotificationPrefs] = useState<NotificationPreferences>(() => {
    const saved = localStorage.getItem("ray_notification_prefs");
    return saved ? JSON.parse(saved) : INITIAL_NOTIFICATION_PREFS;
  });

  const [chatMessages, setChatMessages] = useState<ChatMessage[]>(() => {
    const saved = localStorage.getItem("ray_chats");
    return saved ? JSON.parse(saved) : [GREETING];
  });
  const [isGenerating, setIsGenerating] = useState(false);

  // Plaid action busy flags
  const [connecting, setConnecting] = useState(false);
  const [syncing, setSyncing] = useState(false);

  // Quick modals
  const [showQuickExpense, setShowQuickExpense] = useState(false);
  const [showQuickCash, setShowQuickCash] = useState(false);
  const [quickDesc, setQuickDesc] = useState("");
  const [quickAmount, setQuickAmount] = useState("");
  const [quickCat, setQuickCat] = useState("");
  const [quickCashDesc, setQuickCashDesc] = useState("");
  const [quickCashAmount, setQuickCashAmount] = useState("");

  const availableCategories = deriveCategories(transactions, budgets);

  // Persist cosmetic prefs
  useEffect(() => localStorage.setItem("ray_profile", JSON.stringify(profile)), [profile]);
  useEffect(() => localStorage.setItem("ray_config", JSON.stringify(rayConfig)), [rayConfig]);
  useEffect(
    () => localStorage.setItem("ray_notification_prefs", JSON.stringify(notificationPrefs)),
    [notificationPrefs],
  );
  useEffect(() => localStorage.setItem("ray_chats", JSON.stringify(chatMessages)), [chatMessages]);

  // Login is skipped (personal single-user tool): auto-provision the user via
  // the backend's upsert-by-email endpoint instead of showing a login screen.
  useEffect(() => {
    if (identity) return;
    let cancelled = false;
    // NOTE: must be a syntactically valid address — the backend rejects
    // reserved TLDs like ".local". Override via VITE_DEFAULT_EMAIL.
    const email = import.meta.env.VITE_DEFAULT_EMAIL || "me@raycash.app";
    const name = import.meta.env.VITE_DEFAULT_NAME || "Rayyan";
    setAuthError("");
    (async () => {
      try {
        const user = await api.createOrGetUser(email, name);
        if (!cancelled) setIdentity(saveIdentity(user));
      } catch (err: any) {
        if (!cancelled) {
          setAuthError(err?.message || "Could not reach the RayCash backend. Is it running on :8000?");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [identity, authRetry]);

  // Seed profile name from identity (personal profile fields stay local)
  useEffect(() => {
    if (identity) {
      setProfile((p) => ({
        ...p,
        fullName: identity.displayName || p.fullName,
      }));
    }
  }, [identity]);

  // ---- Data loading --------------------------------------------------------

  const refresh = useCallback(async () => {
    if (!identity) return;
    setLoadError("");
    try {
      const [rawTxns, budgetStatuses, items, goalStatuses, recurringList] = await Promise.all([
        api.getTransactions(identity.userId),
        api.getBudgetStatuses(identity.userId),
        api.getItems(identity.userId),
        api.getGoalStatuses(identity.userId),
        api.getRecurringInsights(identity.userId),
      ]);
      setTransactions(rawTxns.map(adaptTransaction));
      setBudgets(budgetStatuses.map(adaptBudget));
      setAccounts(items.map((it) => adaptItem(it, rawTxns)));
      setGoals(goalStatuses);
      setRecurring(recurringList);
    } catch (err: any) {
      setLoadError(err?.message || "Failed to load your data from the backend.");
    }
  }, [identity]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // ---- Transaction handlers ------------------------------------------------

  const persistManualTransaction = async (input: api.ManualTransactionInput) => {
    if (!identity) return;
    try {
      await api.createManualTransaction(identity.userId, input);
      await refresh();
    } catch (err: any) {
      setLoadError(err?.message || "Could not save the transaction.");
    }
  };

  // Called by TransactionsTab — converts a design Transaction into a manual entry.
  const addTransaction = async (t: Transaction) => {
    const iso = new Date(t.timestamp || Date.now()).toISOString().slice(0, 10);
    await persistManualTransaction({
      amount: t.amount,
      merchant_name: t.description,
      category: t.category,
      date: iso,
      posted: t.status === "Paid",
    });
  };

  const deleteTransaction = async (id: string) => {
    if (!identity) return;
    try {
      await api.deleteTransaction(id, identity.userId);
      await refresh();
    } catch (err: any) {
      setLoadError(err?.message || "Could not delete the transaction.");
    }
  };

  // ---- Budget handlers -----------------------------------------------------

  const updateBudgetLimit = async (id: string, newLimit: number) => {
    if (!identity) return;
    try {
      await api.updateBudget(id, identity.userId, { limit_amount: newLimit });
      await refresh();
    } catch (err: any) {
      setLoadError(err?.message || "Could not update the budget.");
    }
  };

  const addBudgetCategory = async (b: Budget) => {
    if (!identity) return;
    try {
      await api.createBudget(identity.userId, { category: b.category, limit_amount: b.limit });
      await refresh();
    } catch (err: any) {
      setLoadError(err?.message || "Could not create the budget.");
    }
  };

  // ---- Plaid handlers ------------------------------------------------------

  const handleConnectBank = async () => {
    if (!identity || connecting) return;
    setConnecting(true);
    setLoadError("");
    try {
      await api.connectMockBankAndSync(identity.userId);
      await refresh();
    } catch (err: any) {
      setLoadError(err?.message || "Could not connect the bank.");
    } finally {
      setConnecting(false);
    }
  };

  const handleSyncAll = async () => {
    if (!identity || syncing) return;
    setSyncing(true);
    setLoadError("");
    try {
      const items = await api.getItems(identity.userId);
      await Promise.all(items.map((it) => api.syncItem(it.id, identity.userId)));
      await refresh();
    } catch (err: any) {
      setLoadError(err?.message || "Could not sync transactions.");
    } finally {
      setSyncing(false);
    }
  };

  // ---- Quick add modals ----------------------------------------------------

  const handleQuickExpenseSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const amt = parseFloat(quickAmount);
    if (!quickDesc.trim() || isNaN(amt)) return;
    await persistManualTransaction({
      amount: -Math.abs(amt),
      merchant_name: quickDesc.trim(),
      category: quickCat || availableCategories[0] || "Uncategorized",
      date: new Date().toISOString().slice(0, 10),
      posted: true,
    });
    setQuickDesc("");
    setQuickAmount("");
    setShowQuickExpense(false);
  };

  const handleQuickCashSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const amt = parseFloat(quickCashAmount);
    if (!quickCashDesc.trim() || isNaN(amt)) return;
    await persistManualTransaction({
      amount: Math.abs(amt),
      merchant_name: quickCashDesc.trim(),
      category: "Income",
      date: new Date().toISOString().slice(0, 10),
      posted: true,
    });
    setQuickCashDesc("");
    setQuickCashAmount("");
    setShowQuickCash(false);
  };

  // ---- Ray chat (streaming agent) -----------------------------------------

  const handleSendMessageToRay = async (text: string) => {
    if (!identity || !text.trim() || isGenerating) return;

    // Build history from prior messages, dropping any leading assistant
    // turns (Anthropic requires the first message to be from the user).
    const history = chatMessages.map((m) => ({
      role: m.sender === "user" ? ("user" as const) : ("assistant" as const),
      content: m.text,
    }));
    while (history.length && history[0].role !== "user") history.shift();

    const userMessage: ChatMessage = {
      id: "u_" + Date.now(),
      sender: "user",
      text: text.trim(),
      timestamp: Date.now(),
    };
    const rayId = "r_" + Date.now();
    const rayPlaceholder: ChatMessage = { id: rayId, sender: "ray", text: "", timestamp: Date.now() };
    setChatMessages((prev) => [...prev, userMessage, rayPlaceholder]);
    setIsGenerating(true);

    let streamed = "";
    let errored = false;
    const setRayText = (txt: string) =>
      setChatMessages((prev) => prev.map((m) => (m.id === rayId ? { ...m, text: txt } : m)));

    try {
      await api.streamAgentChat(identity.userId, text.trim(), history, (ev) => {
        if (ev.type === "tool_call" && !streamed) {
          setRayText(`_Looking up your ${ev.name.replace(/_/g, " ").replace(/^get /, "")}…_`);
        } else if (ev.type === "text") {
          streamed += ev.delta;
          setRayText(streamed);
        } else if (ev.type === "error") {
          errored = true;
          setRayText(`⚠️ ${ev.message}`);
        }
      });
      if (!streamed && !errored) setRayText("I couldn't generate a response. Try rephrasing your question.");
    } catch (err: any) {
      setRayText(`⚠️ **Coaching Service Error**: ${err?.message || err}`);
    } finally {
      setIsGenerating(false);
    }
  };

  // ---- Logout / reset (local session only — never wipes backend data) ------

  const handleLogout = () => {
    if (!confirm("Sign out of RayCash on this device? Your account data on the server is kept safe.")) {
      return;
    }
    clearIdentity();
    localStorage.removeItem("ray_chats");
    setChatMessages([GREETING]);
    setIdentity(null);
    setTransactions([]);
    setBudgets([]);
    setAccounts([]);
    setCurrentTab("dashboard");
  };

  // ---- Render --------------------------------------------------------------

  // No login screen — we're either provisioning the single user or the backend
  // is unreachable. Show a minimal status instead of a form.
  if (!identity) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center p-4">
        <div className="glass-card rounded-3xl p-8 text-center max-w-sm w-full">
          {authError ? (
            <>
              <h2 className="font-display font-extrabold text-on-background text-lg mb-2">
                Can't reach RayCash
              </h2>
              <p className="text-xs text-on-surface-variant mb-5 leading-relaxed">{authError}</p>
              <button
                onClick={() => {
                  setAuthError("");
                  setAuthRetry((n) => n + 1);
                }}
                className="bg-primary text-white font-bold py-3 px-5 rounded-2xl text-xs hover:brightness-105 active:scale-98 transition-all cursor-pointer"
              >
                Retry
              </button>
            </>
          ) : (
            <p className="text-xs font-semibold text-on-surface-variant">Loading your workspace…</p>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background flex flex-col md:flex-row">
      <Sidebar
        currentTab={currentTab}
        setCurrentTab={(tabId) => {
          setCurrentTab(tabId);
          setSearchTerm("");
        }}
        onLogout={handleLogout}
      />

      <div className="flex-1 md:pl-64 flex flex-col min-h-screen pb-20 md:pb-6">
        <Header
          profile={profile}
          currentTab={currentTab}
          searchTerm={searchTerm}
          budgets={budgets}
          onSearchChange={currentTab === "transactions" ? setSearchTerm : undefined}
          onJumpToTab={(tabId) => {
            setCurrentTab(tabId);
            setSearchTerm("");
          }}
        />

        <main className="p-6 flex-1">
          {api.DEMO_MODE && (
            <div className="mb-4 rounded-2xl bg-primary/5 border border-primary/15 px-4 py-2.5 text-xs text-on-surface-variant">
              <span className="font-bold text-primary">Demo mode.</span> You're looking at sample data for a
              made-up college student, and Ray's answers are scripted. Run the backend locally for the live
              Claude agent.
            </div>
          )}
          {loadError && (
            <div className="mb-4 bg-rose-50 border border-rose-100 text-rose-600 text-xs font-semibold p-3.5 rounded-2xl flex items-center gap-2">
              <span className="material-symbols-outlined text-[18px]">error</span>
              <span>{loadError}</span>
            </div>
          )}

          {currentTab === "dashboard" && (
            <OverviewTab
              accounts={accounts}
              transactions={transactions}
              budgets={budgets}
              onJumpToTab={setCurrentTab}
              onOpenAddTransactionModal={() => setShowQuickExpense(true)}
              onOpenAddCashModal={() => setShowQuickCash(true)}
            />
          )}

          {currentTab === "transactions" && (
            <TransactionsTab
              transactions={transactions}
              searchTerm={searchTerm}
              setSearchTerm={setSearchTerm}
              onAddTransaction={addTransaction}
              onDeleteTransaction={deleteTransaction}
              categories={availableCategories}
            />
          )}

          {currentTab === "budgeting" && (
            <BudgetingTab
              budgets={budgets}
              onUpdateBudgetLimit={updateBudgetLimit}
              onAddBudget={addBudgetCategory}
              categories={availableCategories}
            />
          )}

          {currentTab === "reports" && (
            <ReportsTab budgets={budgets} transactions={transactions} goals={goals} recurring={recurring} />
          )}

          {currentTab === "ray" && (
            <RayTab
              messages={chatMessages}
              onSendMessage={handleSendMessageToRay}
              isGenerating={isGenerating}
              transactions={transactions}
              budgets={budgets}
              profile={profile}
            />
          )}

          {currentTab === "settings" && (
            <SettingsTab
              profile={profile}
              setProfile={setProfile}
              accounts={accounts}
              rayConfig={rayConfig}
              setRayConfig={setRayConfig}
              notificationPrefs={notificationPrefs}
              setNotificationPrefs={setNotificationPrefs}
              onLogout={handleLogout}
              onConnectBank={handleConnectBank}
              onSync={handleSyncAll}
              connecting={connecting}
              syncing={syncing}
            />
          )}
        </main>
      </div>

      {/* Quick Add Expense Modal */}
      {showQuickExpense && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-3xl max-w-sm w-full p-6 shadow-xl leading-normal text-left relative overflow-hidden animate-in fade-in zoom-in-95 duration-200">
            <div className="flex justify-between items-center mb-5">
              <h4 className="font-display font-extrabold text-on-background text-base">Quick Add Expense</h4>
              <button
                onClick={() => setShowQuickExpense(false)}
                className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 flex items-center justify-center text-zinc-500 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>

            <form onSubmit={handleQuickExpenseSubmit} className="space-y-4">
              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase block mb-1">
                  Expense Name
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Cafe Latte, Campus Bus"
                  value={quickDesc}
                  onChange={(e) => setQuickDesc(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-[11px] font-bold text-on-surface-variant uppercase block mb-1">
                    Cost ($)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    required
                    min="0.01"
                    placeholder="e.g. 5.50"
                    value={quickAmount}
                    onChange={(e) => setQuickAmount(e.target.value)}
                    className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>

                <div>
                  <label className="text-[11px] font-bold text-on-surface-variant uppercase block mb-1">
                    Category
                  </label>
                  <select
                    value={quickCat}
                    onChange={(e) => setQuickCat(e.target.value)}
                    className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value="">Auto</option>
                    {availableCategories.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setShowQuickExpense(false)}
                  className="w-1/2 bg-slate-100 hover:bg-slate-200 font-bold py-3 text-xs text-on-surface-variant cursor-pointer rounded-2xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="w-1/2 bg-primary text-white font-bold py-3 text-xs hover:brightness-105 cursor-pointer rounded-2xl shadow-sm"
                >
                  Confirm Expense
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Quick Add Cash Modal */}
      {showQuickCash && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-3xl max-w-sm w-full p-6 shadow-xl leading-normal text-left relative overflow-hidden animate-in fade-in zoom-in-95 duration-200">
            <div className="flex justify-between items-center mb-5">
              <h4 className="font-display font-extrabold text-on-background text-base">Quick Add Income</h4>
              <button
                onClick={() => setShowQuickCash(false)}
                className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 flex items-center justify-center text-zinc-500 cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>

            <form onSubmit={handleQuickCashSubmit} className="space-y-4">
              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase block mb-1">
                  Income Description
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Internship Stipend, Parents Cash"
                  value={quickCashDesc}
                  onChange={(e) => setQuickCashDesc(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-on-surface-variant uppercase block mb-1">
                  Amount Received ($)
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  min="0.01"
                  placeholder="e.g. 150"
                  value={quickCashAmount}
                  onChange={(e) => setQuickCashAmount(e.target.value)}
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none"
                />
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setShowQuickCash(false)}
                  className="w-1/2 bg-slate-100 hover:bg-slate-200 font-bold py-3 text-xs text-on-surface-variant cursor-pointer rounded-2xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="w-1/2 bg-emerald-600 text-white font-bold py-3 text-xs hover:brightness-105 cursor-pointer rounded-2xl shadow-sm"
                >
                  Apply Cash
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
