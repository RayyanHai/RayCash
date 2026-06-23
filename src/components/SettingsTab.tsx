import React, { useState } from "react";
import { UserProfile, RayConfig, NotificationPreferences, ConnectedAccount } from "../types";

interface SettingsTabProps {
  profile: UserProfile;
  setProfile: (p: UserProfile) => void;
  accounts: ConnectedAccount[];
  rayConfig: RayConfig;
  setRayConfig: (c: RayConfig) => void;
  notificationPrefs: NotificationPreferences;
  setNotificationPrefs: (n: NotificationPreferences) => void;
  onLogout: () => void;
  onConnectBank: () => void;
  onSync: () => void;
  connecting: boolean;
  syncing: boolean;
}

export default function SettingsTab({
  profile,
  setProfile,
  accounts,
  rayConfig,
  setRayConfig,
  notificationPrefs,
  setNotificationPrefs,
  onLogout,
  onConnectBank,
  onSync,
  connecting,
  syncing
}: SettingsTabProps) {
  // Temporary forms state
  const [fullName, setFullName] = useState(profile.fullName);
  const [housingStatus, setHousingStatus] = useState(profile.housingStatus || "");
  const [employment, setEmployment] = useState(profile.employment || "");
  const [monthlyIncome, setMonthlyIncome] = useState(profile.monthlyIncome || "");
  const [isSaved, setIsSaved] = useState(false);

  const handleSaveProfile = (e: React.FormEvent) => {
    e.preventDefault();
    setProfile({
      ...profile,
      fullName,
      housingStatus,
      employment,
      monthlyIncome
    });
    setIsSaved(true);
    setTimeout(() => setIsSaved(false), 3000);
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto text-left">
      
      {/* Save Toast Notice */}
      {isSaved && (
        <div className="bg-emerald-500 text-white font-sans font-bold text-xs p-3.5 rounded-2xl flex items-center gap-2.5 animate-in fade-in slide-in-from-top-3 duration-200">
          <span className="material-symbols-outlined text-[18px]">check_circle</span>
          <span>Your profile has been saved successfully!</span>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        
        {/* Profile Card settings form */}
        <div className="glass-card rounded-3xl p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-3.5 border-b border-outline-variant/15 pb-4">
            <div className="w-10 h-10 bg-indigo-50 rounded-xl flex items-center justify-center text-primary">
              <span className="material-symbols-outlined text-[22px] material-fill">person</span>
            </div>
            <div>
              <h4 className="font-display font-extrabold text-on-background text-[15px]">Your Profile</h4>
              <p className="text-[11px] text-zinc-400 font-semibold uppercase">Personal context Ray can use</p>
            </div>
          </div>

          <form onSubmit={handleSaveProfile} className="space-y-4">
            <div>
              <label className="text-[10.5px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1">
                Full Name
              </label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-2.5 text-xs text-on-background focus:outline-none"
              />
            </div>

            <div>
              <label className="text-[10.5px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1">
                Housing Status
              </label>
              <select
                value={housingStatus}
                onChange={(e) => setHousingStatus(e.target.value)}
                className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-2.5 text-xs text-on-background focus:outline-none cursor-pointer"
              >
                <option value="">Select…</option>
                <option value="On-campus dorm">On-campus dorm</option>
                <option value="Off-campus apartment">Off-campus apartment</option>
                <option value="Living with family">Living with family</option>
                <option value="Renting a house">Renting a house</option>
                <option value="Own home">Own home</option>
                <option value="Other">Other</option>
              </select>
            </div>

            <div>
              <label className="text-[10.5px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1">
                Job / Employment
              </label>
              <textarea
                rows={2}
                value={employment}
                onChange={(e) => setEmployment(e.target.value)}
                placeholder="e.g. Part-time barista, ~15 hrs/wk — or describe your situation in a sentence for Ray"
                className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-2.5 text-xs text-on-background focus:outline-none resize-none placeholder:text-zinc-400"
              />
            </div>

            <div>
              <label className="text-[10.5px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1">
                Monthly Income
              </label>
              <div className="relative">
                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-xs text-zinc-400 font-semibold">$</span>
                <input
                  type="text"
                  inputMode="decimal"
                  value={monthlyIncome}
                  onChange={(e) => setMonthlyIncome(e.target.value)}
                  placeholder="0"
                  className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-2.5 pl-7 text-xs text-on-background focus:outline-none placeholder:text-zinc-400"
                />
              </div>
            </div>

            <button
              type="submit"
              className="w-full bg-primary text-white font-sans font-bold py-3 rounded-2xl text-xs hover:brightness-105 active:scale-98 transition-all cursor-pointer shadow-sm"
            >
              Save Profile
            </button>
          </form>
        </div>

        {/* Ray configuration coaches options */}
        <div className="glass-card rounded-3xl p-6 shadow-sm space-y-6">
          <div className="flex items-center gap-3.5 border-b border-outline-variant/15 pb-4">
            <div className="w-10 h-10 bg-purple-50 rounded-xl flex items-center justify-center text-purple-600">
              <span className="material-symbols-outlined text-[22px] material-fill">smart_toy</span>
            </div>
            <div>
              <h4 className="font-display font-extrabold text-on-background text-[15px]">Ray Coach Configuration</h4>
              <p className="text-[11px] text-zinc-400 font-semibold uppercase">Tune How Ray Coaches You</p>
            </div>
          </div>

          <div className="space-y-4">
            {/* Tone Selector */}
            <div>
              <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-2">
                Coaching Conversation Tone
              </label>
              <div className="grid grid-cols-3 gap-2">
                {(["Savvy Peer", "Formal Guide", "Strict Coach"] as const).map((tone) => (
                  <button
                    key={tone}
                    type="button"
                    onClick={() => setRayConfig({ ...rayConfig, tone })}
                    className={`py-2 px-1.5 rounded-xl text-[10.5px] font-bold border transition-all cursor-pointer text-center ${
                      rayConfig.tone === tone
                        ? "bg-purple-50 text-purple-700 border-purple-200"
                        : "bg-surface-container text-on-surface-variant border-transparent"
                    }`}
                  >
                    {tone}
                  </button>
                ))}
              </div>
            </div>

            {/* Proactive toggles */}
            <div className="flex justify-between items-center py-2 border-b border-outline-variant/10">
              <div>
                <p className="text-xs font-bold text-on-background">Proactive Analysis</p>
                <p className="text-[10px] text-zinc-400">Ray suggests adjustments dynamically</p>
              </div>
              <button
                type="button"
                onClick={() => setRayConfig({ ...rayConfig, proactiveAdvice: !rayConfig.proactiveAdvice })}
                className={`w-11 h-6 rounded-full transition-all relative ${
                  rayConfig.proactiveAdvice ? "bg-primary" : "bg-slate-200"
                }`}
              >
                <div className={`w-4 border-2 border-transparent h-4 bg-white rounded-full absolute top-1/2 -translate-y-1/2 transition-all ${
                  rayConfig.proactiveAdvice ? "right-1" : "left-1"
                }`} />
              </button>
            </div>

            {/* Auto roundup cents */}
            <div className="flex justify-between items-center py-2 border-b border-outline-variant/10 pb-4">
              <div>
                <p className="text-xs font-bold text-on-background">Cent Auto-Roundups</p>
                <p className="text-[10px] text-zinc-400">Redirects round-up change to goals</p>
              </div>
              <button
                type="button"
                onClick={() => setRayConfig({ ...rayConfig, autoRoundups: !rayConfig.autoRoundups })}
                className={`w-11 h-6 rounded-full transition-all relative ${
                  rayConfig.autoRoundups ? "bg-primary" : "bg-slate-200"
                }`}
              >
                <div className={`w-4 border-2 border-transparent h-4 bg-white rounded-full absolute top-1/2 -translate-y-1/2 transition-all ${
                  rayConfig.autoRoundups ? "right-1" : "left-1"
                }`} />
              </button>
            </div>

            {/* AI engine is managed server-side (Anthropic agent + finance tools). */}
            <div className="pt-2">
              <div className="flex items-start gap-2.5 bg-surface-container rounded-2xl p-3.5 border border-outline-variant/10">
                <span className="material-symbols-outlined text-primary text-[18px]">verified_user</span>
                <p className="text-[11px] text-on-surface-variant leading-normal">
                  Ray runs on RayCash's server-side AI agent (Anthropic Claude) with secure access to
                  your finance tools. No API key needed — it's managed for you.
                </p>
              </div>
            </div>
          </div>
        </div>

      </div>

      {/* Linked Banking Plaid Cards sync ledger */}
      <div className="glass-card rounded-3xl p-6 shadow-sm">
        <div className="flex items-center justify-between border-b border-outline-variant/15 pb-4 mb-4 gap-3 flex-wrap">
          <div className="flex items-center gap-3.5">
            <div className="w-10 h-10 bg-emerald-50 rounded-xl flex items-center justify-center text-emerald-600">
              <span className="material-symbols-outlined text-[22px] material-fill">account_balance</span>
            </div>
            <div>
              <h4 className="font-display font-extrabold text-on-background text-[15px]">Linked Bank Accounts</h4>
              <p className="text-[11px] text-zinc-400 font-semibold uppercase">Plaid-secured connections</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {accounts.length > 0 && (
              <button
                type="button"
                onClick={onSync}
                disabled={syncing}
                className="flex items-center gap-1.5 bg-surface-container hover:bg-surface-container-high text-on-surface-variant text-[11px] font-bold px-3.5 py-2 rounded-xl transition-all cursor-pointer disabled:opacity-50"
              >
                <span className={`material-symbols-outlined text-[15px] ${syncing ? "animate-spin" : ""}`}>sync</span>
                <span>{syncing ? "Syncing…" : "Sync"}</span>
              </button>
            )}
            <button
              type="button"
              onClick={onConnectBank}
              disabled={connecting}
              className="flex items-center gap-1.5 bg-primary text-white text-[11px] font-bold px-3.5 py-2 rounded-xl hover:brightness-105 transition-all cursor-pointer disabled:opacity-50 shadow-sm"
            >
              <span className="material-symbols-outlined text-[15px]">add_link</span>
              <span>{connecting ? "Connecting…" : "Connect Bank"}</span>
            </button>
          </div>
        </div>

        {accounts.length === 0 ? (
          <div className="text-center py-8 text-zinc-400">
            <span className="material-symbols-outlined text-[40px] text-zinc-300 mb-2 block">account_balance</span>
            <p className="text-sm font-bold text-on-background">No banks linked yet</p>
            <p className="text-xs leading-relaxed">Click “Connect Bank” to link a sandbox account and sync transactions.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {accounts.map((acc) => (
              <div key={acc.id} className="p-4 bg-surface-container rounded-2xl border border-outline-variant/10 flex justify-between items-center">
                <div className="text-left">
                  <p className="text-xs font-bold text-on-background">{acc.bankName}</p>
                  <p className="text-[9.5px] text-zinc-400 font-sans uppercase font-semibold">
                    {acc.type} •••• {acc.lastFour}
                  </p>
                  <span className="inline-block text-[8px] font-sans font-extrabold uppercase mt-1 px-1.5 py-0.2 rounded-md bg-emerald-50 text-emerald-600">
                    {acc.status}
                  </span>
                </div>

                <div className="text-right">
                  <p className="text-[9px] text-zinc-400 font-bold uppercase tracking-wide">Net synced</p>
                  <span className="text-xs font-display font-black text-on-background">
                    ${Math.abs(acc.balance).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Notifications Alerts Preferences */}
      <div className="glass-card rounded-3xl p-6 shadow-sm">
        <div className="flex items-center gap-3.5 border-b border-outline-variant/15 pb-4 mb-4">
          <div className="w-10 h-10 bg-amber-50 rounded-xl flex items-center justify-center text-amber-600">
            <span className="material-symbols-outlined text-[22px] material-fill">notifications</span>
          </div>
          <div>
            <h4 className="font-display font-extrabold text-on-background text-[15px]">Alert Systems Routing</h4>
            <p className="text-[11px] text-zinc-400 font-semibold uppercase">Channel alert parameters</p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs font-sans">
          {/* Bill due date alerts */}
          <div className="flex justify-between items-center p-3.5 bg-surface-container rounded-2xl border border-outline-variant/5">
            <div>
              <p className="font-bold text-on-background">Housing & Bill Due Dates</p>
              <p className="text-[10px] text-zinc-400 font-semibold">Alert of housing due days</p>
            </div>
            <input
              type="checkbox"
              checked={notificationPrefs.billDueDate}
              onChange={() => setNotificationPrefs({ ...notificationPrefs, billDueDate: !notificationPrefs.billDueDate })}
              className="w-4.5 h-4.5 accent-primary cursor-pointer"
            />
          </div>

          {/* Large transactions */}
          <div className="flex justify-between items-center p-3.5 bg-surface-container rounded-2xl border border-outline-variant/5">
            <div>
              <p className="font-bold text-on-background">Large Spending Warnings</p>
              <p className="text-[10px] text-zinc-400 font-semibold">Flags transactions exceeding $100</p>
            </div>
            <input
              type="checkbox"
              checked={notificationPrefs.largeTransaction}
              onChange={() => setNotificationPrefs({ ...notificationPrefs, largeTransaction: !notificationPrefs.largeTransaction })}
              className="w-4.5 h-4.5 accent-primary cursor-pointer"
            />
          </div>
        </div>
      </div>

      {/* Session */}
      <div className="p-6 rounded-3xl bg-rose-50 border border-rose-200/60 shadow-sm space-y-4">
        <div className="flex items-center gap-3.5">
          <div className="w-10 h-10 bg-rose-100 rounded-xl flex items-center justify-center text-rose-500">
            <span className="material-symbols-outlined text-[22px] material-fill">logout</span>
          </div>
          <div>
            <h4 className="font-display font-extrabold text-rose-800 text-[15px]">Sign Out</h4>
            <p className="text-[11px] text-rose-600 font-semibold uppercase">End your session on this device</p>
          </div>
        </div>

        <p className="text-xs text-rose-600 font-medium leading-relaxed">
          This signs you out of RayCash on this device and clears your local chat history. Your account data on the server — linked banks, transactions, budgets, and goals — is kept safe.
        </p>

        <button
          onClick={onLogout}
          className="bg-rose-600 hover:bg-rose-700 text-white font-sans font-bold text-xs py-3 px-5 rounded-2xl cursor-pointer shadow-md shadow-rose-200/50 transition-all active:scale-95"
        >
          Sign Out
        </button>
      </div>

    </div>
  );
}
