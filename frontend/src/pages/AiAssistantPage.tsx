import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Code2, Pin, Send, ShieldCheck, Sparkles, AlertTriangle } from "lucide-react";
import { api } from "../api/client";
import type { AiQueryResponse } from "../api/types";
import { DynamicWidgetChart } from "../components/charts/DynamicWidgetChart";

interface AiAssistantPageProps {
  reportingCurrency: string;
  canManageDashboards: boolean;
}

const STARTER_PROMPTS = [
  "Monthly confirmed order value by sales team",
  "Top 10 products by confirmed order value",
  "Manufacturing orders and scrap quantity by month",
  "On-time completion rate by company",
];

export function AiAssistantPage({ reportingCurrency, canManageDashboards }: AiAssistantPageProps) {
  const qc = useQueryClient();
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<Array<{ prompt: string; result: AiQueryResponse }>>([]);
  const [openSqlIdx, setOpenSqlIdx] = useState<number | null>(null);
  const [pinnedIdx, setPinnedIdx] = useState<Record<number, boolean>>({});
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const statusQ = useQuery({ queryKey: ["ai-status"], queryFn: api.aiStatus });

  const askMut = useMutation({
    mutationFn: (prompt: string) => api.aiQuery(prompt, reportingCurrency),
    onSuccess: (result, prompt) => {
      setErrMsg(null);
      setHistory((prev) => [{ prompt, result }, ...prev]);
      setInput("");
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "AI query failed"),
  });

  const pinMut = useMutation({
    mutationFn: ({ idx, item }: { idx: number; item: AiQueryResponse }) =>
      api.saveWidget(item.spec, false).then(() => idx),
    onSuccess: (idx) => {
      setPinnedIdx((p) => ({ ...p, [idx]: true }));
      qc.invalidateQueries({ queryKey: ["saved-widgets"] });
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Could not pin widget"),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!input.trim() || askMut.isPending) return;
    askMut.mutate(input.trim());
  }

  const st = statusQ.data;
  const badgeColor =
    st?.privacy_mode === "local"
      ? "bg-emerald-50 border-emerald-200 text-emerald-800"
      : st?.privacy_mode === "approved_external"
        ? "bg-amber-50 border-amber-200 text-amber-800"
        : "bg-slate-100 border-slate-200 text-slate-600";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-indigo-600" /> Ask DuSense (Governed AI)
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Local-first LLM translates questions into validated semantic specs — never raw SQL.
          </p>
        </div>
        {st && (
          <div className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${badgeColor}`}>
            {st.privacy_mode === "local" ? (
              <ShieldCheck className="w-3.5 h-3.5" />
            ) : (
              <AlertTriangle className="w-3.5 h-3.5" />
            )}
            <span>{st.privacy_notice}</span>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about Sales or Manufacturing metrics (e.g., Monthly confirmed order value by team)..."
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
          <button
            type="submit"
            disabled={askMut.isPending || !st?.enabled}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 px-4 py-2 text-sm font-medium text-white"
          >
            <Send className="w-4 h-4" /> {askMut.isPending ? "Thinking..." : "Ask"}
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {STARTER_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setInput(p)}
              className="rounded-full bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 px-3 py-1 text-xs text-slate-600 transition"
            >
              {p}
            </button>
          ))}
        </div>

        {errMsg && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {errMsg}
          </div>
        )}
      </form>

      <div className="space-y-4">
        {history.map((entry, idx) => (
          <div key={idx} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="text-xs text-slate-400">Question: &ldquo;{entry.prompt}&rdquo;</p>
                <h2 className="text-base font-semibold text-slate-900 mt-0.5">{entry.result.spec.title}</h2>
                <p className="text-xs text-slate-600 mt-1">{entry.result.summary}</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setOpenSqlIdx(openSqlIdx === idx ? null : idx)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-50"
                >
                  <Code2 className="w-3.5 h-3.5" /> {openSqlIdx === idx ? "Hide Spec & SQL" : "View Spec & SQL"}
                </button>
                {canManageDashboards && (
                  <button
                    disabled={Boolean(pinnedIdx[idx]) || pinMut.isPending}
                    onClick={() => pinMut.mutate({ idx, item: entry.result })}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 border border-indigo-200 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-60"
                  >
                    <Pin className="w-3.5 h-3.5" /> {pinnedIdx[idx] ? "Pinned!" : "Pin to Dashboard"}
                  </button>
                )}
              </div>
            </div>

            <DynamicWidgetChart
              spec={entry.result.spec}
              columns={entry.result.columns}
              rows={entry.result.rows}
            />

            {openSqlIdx === idx && (
              <div className="rounded-lg bg-slate-950 text-slate-100 p-4 text-[11px] font-mono space-y-2 overflow-x-auto">
                <div>
                  <span className="text-indigo-400">/* Validated WidgetQuerySpec */</span>
                  <pre className="mt-1">{JSON.stringify(entry.result.spec, null, 2)}</pre>
                </div>
                <div>
                  <span className="text-emerald-400">/* Compiled RLS-Enforced DuckDB SQL */</span>
                  <pre className="mt-1 whitespace-pre-wrap">{entry.result.compiled_sql}</pre>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
