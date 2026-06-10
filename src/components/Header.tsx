import React, { useState } from "react";
import { UserProfile, Budget } from "../types";
import { avatarFor } from "../lib/adapters";

interface HeaderProps {
  profile: UserProfile;
  currentTab: string;
  onSearchChange?: (term: string) => void;
  searchTerm?: string;
  onJumpToTab: (tabId: string) => void;
  budgets?: Budget[];
}

export default function Header({ profile, currentTab, onSearchChange, searchTerm = "", onJumpToTab, budgets = [] }: HeaderProps) {
  const [showNotifications, setShowNotifications] = useState(false);
  const [allRead, setAllRead] = useState(false);

  // Notifications derived from the user's real budget statuses.
  const derived = (() => {
    const items: { id: string; title: string; text: string }[] = [];
    for (const b of budgets) {
      if (b.limit <= 0) continue;
      const pct = Math.round((b.spent / b.limit) * 100);
      if (b.spent > b.limit) {
        items.push({
          id: "over_" + b.id,
          title: "Over budget ⚠️",
          text: `Your '${b.category}' budget is over — $${b.spent.toFixed(2)} of $${b.limit.toFixed(2)} (${pct}%).`,
        });
      } else if (pct >= 80) {
        items.push({
          id: "near_" + b.id,
          title: "Budget watch 👀",
          text: `Your '${b.category}' budget is at ${pct}% ($${b.spent.toFixed(2)} / $${b.limit.toFixed(2)}).`,
        });
      }
    }
    if (items.length === 0) {
      items.push({
        id: "clear",
        title: "All clear ✅",
        text: "No budget alerts right now. You're on track.",
      });
    }
    return items;
  })();

  const notifications = derived.map((n) => ({ ...n, time: "now", read: allRead }));
  const unreadCount = allRead ? 0 : derived.length;

  const getGreeting = () => {
    const hr = new Date().getHours();
    if (hr < 12) return "Good morning";
    if (hr < 17) return "Good afternoon";
    return "Good evening";
  };

  const getTabTitle = () => {
    switch (currentTab) {
      case "dashboard": return "Portfolio Overview";
      case "transactions": return "Transaction Ledger";
      case "reports": return "Category Analyzers";
      case "ray": return "Ray — AI Spend Coach";
      case "budgeting": return "Dorm & Living Budgets";
      case "settings": return "System Configuration";
      default: return "Workspace";
    }
  };

  const markAllRead = () => {
    setAllRead(true);
  };

  return (
    <header className="sticky top-0 bg-background/80 backdrop-blur-md border-b border-outline-variant/10 py-5 px-6 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 z-30">
      <div>
        <p className="text-on-surface-variant font-bold text-xs uppercase tracking-wider mb-0.5 font-display flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
          {getGreeting()}, {profile.fullName.split(" ")[0]}
        </p>
        <h2 className="text-2xl font-display font-extrabold text-on-background tracking-tight">
          {getTabTitle()}
        </h2>
      </div>

      <div className="flex items-center gap-4 w-full sm:w-auto justify-end">
        {/* Universal Search (Only if supported by the active view) */}
        {onSearchChange && (
          <div className="relative w-full max-w-xs sm:w-64">
            <span className="material-symbols-outlined text-on-surface-variant absolute left-3.5 top-1/2 -translate-y-1/2 text-[18px]">
              search
            </span>
            <input
              type="text"
              placeholder="Search ledger entries..."
              value={searchTerm}
              onChange={(e) => onSearchChange(e.target.value)}
              className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl pl-10 pr-4 py-2.5 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary focus:border-primary transition-all shadow-sm"
            />
          </div>
        )}

        {/* Sync Status Badge */}
        <div className="hidden lg:flex items-center gap-1.5 px-3 py-1.5 bg-primary/5 rounded-full text-primary border border-primary/10">
          <span className="material-symbols-outlined text-[14px]">sync</span>
          <span className="text-[10px] font-sans font-bold uppercase tracking-wider">Secure Sync Live</span>
        </div>

        {/* Notification bell */}
        <div className="relative">
          <button
            onClick={() => setShowNotifications(!showNotifications)}
            className="w-10 h-10 rounded-2xl bg-surface-container flex items-center justify-center border border-outline-variant/10 text-on-surface-variant hover:text-on-surface hover:bg-surface-container-high transition-all cursor-pointer relative"
          >
            <span className="material-symbols-outlined font-semibold text-[20px]">notifications</span>
            {unreadCount > 0 && (
              <span className="absolute -top-1.5 -right-1.5 bg-error text-white font-sans text-[10px] font-extrabold px-1.5 py-0.5 rounded-full shadow-md animate-bounce">
                {unreadCount}
              </span>
            )}
          </button>

          {/* Notifications Dropdown */}
          {showNotifications && (
            <div className="absolute right-0 mt-3 w-80 bg-white rounded-3xl border border-outline-variant/20 shadow-xl overflow-hidden z-50 text-xs">
              <div className="p-4 bg-surface-container border-b border-outline-variant/15 flex justify-between items-center">
                <span className="font-display font-extrabold text-on-background text-[13px]">Recent Notifications</span>
                {unreadCount > 0 && (
                  <button
                    onClick={markAllRead}
                    className="text-[10px] font-sans font-bold text-primary hover:underline cursor-pointer"
                  >
                    Mark all read
                  </button>
                )}
              </div>
              <div className="divide-y divide-outline-variant/10 max-h-64 overflow-y-auto custom-scrollbar">
                {notifications.map((notif) => (
                  <div
                    key={notif.id}
                    className={`p-3.5 transition-all text-left ${
                      notif.read ? "bg-white text-on-surface-variant" : "bg-primary-container/[0.03] text-on-background"
                    }`}
                  >
                    <div className="flex justify-between items-start mb-0.5">
                      <span className="font-bold text-[11px] block text-on-background leading-normal">
                        {notif.title}
                      </span>
                      <span className="text-[9px] text-zinc-400 font-semibold">{notif.time}</span>
                    </div>
                    <p className="text-[11px] text-on-surface-variant leading-relaxed">
                      {notif.text}
                    </p>
                  </div>
                ))}
              </div>
              <div className="p-3 bg-surface-container-low text-center border-t border-outline-variant/10">
                <button
                  onClick={() => {
                    setShowNotifications(false);
                    onJumpToTab("settings");
                  }}
                  className="font-semibold text-[10px] text-on-surface-variant hover:text-primary transition-all cursor-pointer"
                >
                  Manage alert configurations
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Student Profile User Summary */}
        <div 
          onClick={() => onJumpToTab("settings")}
          className="flex items-center gap-3 pl-2.5 pb-0.5 cursor-pointer hover:bg-surface-container-low p-1.5 rounded-2xl transition-all"
        >
          <img
            src={profile.avatar || avatarFor(profile.fullName)}
            alt={profile.fullName}
            referrerPolicy="no-referrer"
            className="w-10 h-10 rounded-2xl object-cover shadow-sm bg-neutral-200 border border-outline-variant/15"
          />
          <div className="text-left hidden sm:block">
            <span className="text-xs font-bold text-on-background leading-none block">
              {profile.fullName}
            </span>
            <span className="text-[9.5px] font-semibold text-on-surface-variant font-mono">
              {profile.studentId}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
