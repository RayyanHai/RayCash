import React, { useState } from "react";
import { createOrGetUser } from "../lib/api";
import { saveIdentity, type Identity } from "../lib/identity";

interface LoginGateProps {
  onAuth: (identity: Identity) => void;
}

/**
 * First-run identity. The backend has no auth (single-user personal tool),
 * but every endpoint needs a user_id. We upsert a user by email and store it.
 */
export default function LoginGate({ onAuth }: LoginGateProps) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) return;
    setLoading(true);
    setError("");
    try {
      const user = await createOrGetUser(email.trim(), name.trim() || undefined);
      onAuth(saveIdentity(user));
    } catch (err: any) {
      setError(err?.message || "Could not reach the RayCash backend. Is it running on :8000?");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="flex items-center gap-3 justify-center mb-8">
          <div className="w-12 h-12 bg-primary rounded-2xl flex items-center justify-center shadow-md shadow-primary/20">
            <span className="material-symbols-outlined text-white material-fill text-[28px]">
              account_balance_wallet
            </span>
          </div>
          <div className="text-left">
            <h1 className="font-display font-black text-2xl text-primary leading-tight">RayCash</h1>
            <p className="text-[12px] font-semibold text-on-surface-variant uppercase tracking-wider">
              College Finance
            </p>
          </div>
        </div>

        <div className="glass-card rounded-3xl p-7 shadow-sm">
          <h2 className="font-display font-extrabold text-on-background text-lg mb-1">Welcome to RayCash</h2>
          <p className="text-xs text-on-surface-variant mb-6 leading-relaxed">
            Enter your details to load your financial workspace. We'll connect you to your live
            RayCash account.
          </p>

          <form onSubmit={handleSubmit} className="space-y-4 text-left">
            <div>
              <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                Full Name
              </label>
              <input
                type="text"
                placeholder="e.g. Jordan Miller"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div>
              <label className="text-[11px] font-bold text-on-surface-variant uppercase tracking-wider block mb-1.5">
                School Email
              </label>
              <input
                type="email"
                required
                placeholder="you@school.edu"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-surface-container border border-outline-variant/20 rounded-2xl p-3 text-xs text-on-background focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            {error && (
              <div className="bg-rose-50 border border-rose-100 text-rose-600 text-[11px] font-semibold p-3 rounded-2xl leading-relaxed">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !email.trim()}
              className="w-full bg-primary text-white font-bold py-3.5 rounded-2xl text-xs hover:brightness-105 active:scale-98 transition-all shadow-sm disabled:opacity-50 cursor-pointer"
            >
              {loading ? "Connecting…" : "Enter RayCash"}
            </button>
          </form>
        </div>

        <p className="text-center text-[10px] text-zinc-400 mt-5 font-semibold">
          Personal finance workspace · Plaid-secured · AI Spend Coach
        </p>
      </div>
    </div>
  );
}
