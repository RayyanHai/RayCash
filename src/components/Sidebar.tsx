import React from "react";

interface SidebarProps {
  currentTab: string;
  setCurrentTab: (tab: string) => void;
  onLogout: () => void;
}

export default function Sidebar({ currentTab, setCurrentTab, onLogout }: SidebarProps) {
  const tabs = [
    { id: "dashboard", label: "Dashboard", icon: "dashboard" },
    { id: "transactions", label: "Transactions", icon: "receipt_long" },
    { id: "budgeting", label: "Budget", icon: "account_balance_wallet" },
    { id: "reports", label: "Reports", icon: "analytics" },
    { id: "ray", label: "Ray", icon: "smart_toy" },
    { id: "settings", label: "Settings", icon: "settings" }
  ];

  return (
    <>
      {/* Sidebar for Desktop */}
      <aside className="fixed left-0 top-0 h-screen w-64 p-4 flex flex-col justify-between bg-surface-container border-r border-outline-variant/20 shadow-md z-40 hidden md:flex">
        <div className="space-y-6">
          {/* Brand Header */}
          <div className="flex items-center gap-3 px-4 py-6">
            <div className="w-10 h-10 bg-primary rounded-xl flex items-center justify-center shadow-md shadow-primary/20">
              <span className="material-symbols-outlined text-white material-fill text-[24px]">
                account_balance_wallet
              </span>
            </div>
            <div>
              <h1 className="font-display font-black text-xl text-primary leading-tight">RayCash</h1>
              <p className="text-[12px] font-semibold text-on-surface-variant uppercase tracking-wider">
                College Finance
              </p>
            </div>
          </div>

          {/* Navigation Links */}
          <nav className="space-y-1.5">
            {tabs.map((tab) => {
              const isActive = currentTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setCurrentTab(tab.id)}
                  id={`nav-tab-${tab.id}`}
                  className={`w-full flex items-center gap-3.5 px-4 py-3.5 rounded-2xl font-sans transition-all duration-200 cursor-pointer text-left ${
                    isActive
                      ? "bg-primary-container text-on-primary-container font-bold shadow-sm translate-x-1"
                      : "text-on-surface-variant hover:text-on-surface hover:bg-surface-container-highest"
                  }`}
                >
                  <span className={`material-symbols-outlined text-[22px] ${isActive ? "material-fill" : ""}`}>
                    {tab.icon}
                  </span>
                  <span className="text-sm font-semibold tracking-wide">{tab.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Footer actions */}
        <div className="pt-6 border-t border-outline-variant/30 space-y-1">
          <button
            onClick={() => setCurrentTab("settings")}
            className="w-full flex items-center gap-3 px-4 py-3 text-on-surface-variant hover:text-on-surface hover:bg-surface-container-highest transition-all rounded-2xl cursor-pointer text-left"
          >
            <span className="material-symbols-outlined text-[20px]">contact_support</span>
            <span className="text-sm font-semibold">Support</span>
          </button>
          
          <button
            onClick={onLogout}
            className="w-full flex items-center gap-3 px-4 py-3 text-on-surface-variant hover:text-error hover:bg-error-container/20 transition-all rounded-2xl cursor-pointer text-left"
          >
            <span className="material-symbols-outlined text-[20px] text-error">logout</span>
            <span className="text-sm font-semibold">Reset Data</span>
          </button>

          <div className="mt-4 p-4 bg-primary rounded-2xl shadow-lg relative overflow-hidden group">
            <div className="absolute -right-8 -top-8 w-20 h-20 bg-white/10 rounded-full blur-xl transition-all group-hover:scale-125 duration-500"></div>
            <p className="text-white font-bold text-sm mb-1">Get Premium</p>
            <p className="text-white/80 text-[11px] leading-tight mb-3">
              Unlock personalized multi-bank AI forecasting.
            </p>
            <button 
              onClick={() => setCurrentTab("settings")}
              className="w-full bg-white text-primary font-bold py-2 rounded-xl text-xs hover:brightness-105 active:scale-95 transition-all shadow-sm cursor-pointer"
            >
              Upgrade
            </button>
          </div>
        </div>
      </aside>

      {/* Bottom Nav for Mobile Screens */}
      <nav className="fixed bottom-0 left-0 right-0 bg-white/95 backdrop-blur-xl border-t border-outline-variant/30 md:hidden flex justify-around items-center py-2 px-3 z-50 shadow-lg">
        {tabs.slice(0, 5).map((tab) => {
          const isActive = currentTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setCurrentTab(tab.id)}
              className={`flex flex-col items-center gap-1 py-1 px-3 rounded-xl transition-all duration-200 cursor-pointer ${
                isActive ? "text-primary scale-105" : "text-on-surface-variant"
              }`}
            >
              <span className={`material-symbols-outlined text-[24px] ${isActive ? "material-fill" : ""}`}>
                {tab.icon}
              </span>
              <span className="text-[10px] font-bold tracking-wide">{tab.label}</span>
            </button>
          );
        })}
        <button
          onClick={() => setCurrentTab("settings")}
          className={`flex flex-col items-center gap-1 py-1 px-3 rounded-xl transition-all duration-200 cursor-pointer ${
            currentTab === "settings" ? "text-primary scale-105" : "text-on-surface-variant"
          }`}
        >
          <span className={`material-symbols-outlined text-[24px] ${currentTab === "settings" ? "material-fill" : ""}`}>
            settings
          </span>
          <span className="text-[10px] font-bold tracking-wide">Settings</span>
        </button>
      </nav>
    </>
  );
}
