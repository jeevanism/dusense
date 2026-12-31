import { useState, type FormEvent } from "react";
import { ShieldCheck } from "lucide-react";
import { api, IS_DEMO_MODE } from "../api/client";
import type { UserPrincipal } from "../api/types";

interface LoginPageProps {
  onSuccess: (user: UserPrincipal) => void;
}

export function LoginPage({ onSuccess }: LoginPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.login(email, password);
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 px-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl p-8 border border-slate-200">
        <p className="text-[11px] font-semibold tracking-[0.2em] text-indigo-600 uppercase">
          CONNECT → SENSE → UNDERSTAND → ACT
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 mt-2">DuSense</h1>
        <p className="text-sm text-slate-500 mt-1">
          Make sense of your Odoo data. Standalone analytics for Odoo 20 Community Edition.
        </p>

        {IS_DEMO_MODE && (
          <div className="mt-4 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-xs px-3 py-2">
            <strong>Interactive Demo (sample data):</strong> enter any email and password to re-enter the static preview.
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-7 space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@company.com"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {error && (
            <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-medium text-sm rounded-lg py-2.5 transition"
          >
            {loading ? "Signing in..." : "Sign in to DuSense"}
          </button>
        </form>

        <div className="mt-6 pt-4 border-t border-slate-100 flex items-center gap-2 text-xs text-slate-500">
          <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>Standalone Auth — works even when Odoo is offline.</span>
        </div>
      </div>
    </div>
  );
}
