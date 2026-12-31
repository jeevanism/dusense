import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, RotateCcw, Send, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../api/client";

interface SystemPageProps {
  canAdminSync: boolean;
  canAdminUsers: boolean;
  canExport: boolean;
}

export function SystemPage({ canAdminSync, canAdminUsers, canExport }: SystemPageProps) {
  const qc = useQueryClient();
  const statusQ = useQuery({ queryKey: ["sync-status"], queryFn: api.syncStatus });
  const catalogQ = useQuery({ queryKey: ["semantic-catalogs"], queryFn: api.semanticCatalogs });
  const digestsQ = useQuery({ queryKey: ["digests"], queryFn: api.listDigests });
  const auditQ = useQuery({
    queryKey: ["audit-logs"],
    queryFn: api.auditLogs,
    enabled: canAdminUsers,
  });

  const [dName, setDName] = useState("");
  const [dVert, setDVert] = useState<"sales" | "mrp">("sales");
  const [dChan, setDChan] = useState<"email" | "slack">("email");
  const [dRecip, setDRecip] = useState("");
  const [dCron, setDCron] = useState("0 8 * * 1");
  const [digestMsg, setDigestMsg] = useState<string | null>(null);

  const rollbackMut = useMutation({
    mutationFn: (snapshotId: string) => api.rollback(snapshotId),
    onSuccess: () => qc.invalidateQueries(),
  });

  const syncMut = useMutation({
    mutationFn: (fullRefresh: boolean) => api.syncNow(fullRefresh),
    onSuccess: (res) => {
      setDigestMsg(`Sync published snapshot ${res.snapshot.snapshot_id} (${res.rows_extracted} rows).`);
      qc.invalidateQueries();
    },
    onError: (err) => setDigestMsg(err instanceof Error ? err.message : "Sync failed"),
  });

  const createDigestMut = useMutation({
    mutationFn: () =>
      api.createDigest({ name: dName, vertical: dVert, channel: dChan, recipient: dRecip, cron_expr: dCron }),
    onSuccess: () => {
      setDName("");
      setDRecip("");
      setDigestMsg("Scheduled digest created.");
      qc.invalidateQueries({ queryKey: ["digests"] });
    },
    onError: (err) => setDigestMsg(err instanceof Error ? err.message : "Failed to create digest"),
  });

  const sendMut = useMutation({
    mutationFn: (id: number) => api.sendDigestNow(id),
    onSuccess: (res) => {
      setDigestMsg(`Digest sent (snapshot ${res.snapshot_id}).`);
      qc.invalidateQueries({ queryKey: ["digests"] });
    },
    onError: (err) => setDigestMsg(err instanceof Error ? err.message : "Delivery failed"),
  });

  const delMut = useMutation({
    mutationFn: (id: number) => api.deleteDigest(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["digests"] }),
  });

  function onAddDigest(e: FormEvent) {
    e.preventDefault();
    if (!dName.trim() || !dRecip.trim()) return;
    createDigestMut.mutate();
  }

  const status = statusQ.data;
  const activeId = status?.active_snapshot?.snapshot_id;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Sync Monitor, Digests &amp; Governance</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Controlled read-only extraction · Zero dashboard queries against live Odoo 20
          </p>
        </div>
        {canAdminSync && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => syncMut.mutate(false)}
              disabled={syncMut.isPending}
              className="rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-medium px-3 py-1.5"
            >
              {syncMut.isPending ? "Syncing..." : "Run Sync Now"}
            </button>
            <button
              onClick={() => syncMut.mutate(true)}
              disabled={syncMut.isPending}
              className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 text-slate-700 text-xs font-medium px-3 py-1.5"
            >
              Full Refresh
            </button>
          </div>
        )}
      </div>

      {status && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-800 mb-3 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-600" /> Source Protection Guardrails
            </h2>
            <dl className="grid grid-cols-2 gap-y-2 text-xs">
              <dt className="text-slate-500">Source Name</dt>
              <dd className="font-medium">{status.source_name}</dd>
              <dt className="text-slate-500">Ingestion Profile</dt>
              <dd className="font-medium">{status.source_profile}</dd>
              <dt className="text-slate-500">Schedule</dt>
              <dd className="font-mono">{status.schedule_cron}</dd>
              {Object.entries(status.guardrails).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-slate-500">{k.replace(/_/g, " ")}</dt>
                  <dd className="font-medium">{String(v)}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-800 mb-3">Retained Snapshots</h2>
            <div className="space-y-2">
              {status.retained_snapshots.map((sid) => (
                <div
                  key={sid}
                  className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs"
                >
                  <div>
                    <code className="font-semibold text-slate-800">{sid}</code>
                    {sid === activeId && (
                      <span className="ml-2 rounded-full bg-emerald-100 text-emerald-700 px-2 py-0.5 font-medium">
                        Active
                      </span>
                    )}
                  </div>
                  {canAdminSync && sid !== activeId && (
                    <button
                      onClick={() => rollbackMut.mutate(sid)}
                      disabled={rollbackMut.isPending}
                      className="inline-flex items-center gap-1 text-indigo-600 hover:underline font-medium"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Rollback
                    </button>
                  )}
                </div>
              ))}
            </div>
            {status.active_snapshot && (
              <p className="text-xs text-slate-500 mt-3">
                Active <code>marts.duckdb</code>:{" "}
                {(status.active_snapshot.marts_bytes / (1024 * 1024)).toFixed(2)} MB · Odoo{" "}
                {status.active_snapshot.odoo_version}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Scheduled Digests (0.5) */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <h2 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
          <Bell className="w-4 h-4 text-indigo-600" /> Scheduled Email &amp; Slack Digests
        </h2>

        {canExport && (
          <form onSubmit={onAddDigest} className="grid grid-cols-1 md:grid-cols-6 gap-2 text-xs">
            <input
              value={dName}
              onChange={(e) => setDName(e.target.value)}
              placeholder="Digest name"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <select
              value={dVert}
              onChange={(e) => setDVert(e.target.value as "sales" | "mrp")}
              className="rounded-lg border border-slate-300 px-2 py-1.5 bg-white"
            >
              <option value="sales">Sales</option>
              <option value="mrp">Manufacturing</option>
            </select>
            <select
              value={dChan}
              onChange={(e) => setDChan(e.target.value as "email" | "slack")}
              className="rounded-lg border border-slate-300 px-2 py-1.5 bg-white"
            >
              <option value="email">SMTP Email</option>
              <option value="slack">Slack Webhook</option>
            </select>
            <input
              value={dRecip}
              onChange={(e) => setDRecip(e.target.value)}
              placeholder={dChan === "email" ? "cfo@company.com" : "https://hooks.slack.com/..."}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <input
              value={dCron}
              onChange={(e) => setDCron(e.target.value)}
              placeholder="0 8 * * 1"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono"
            />
            <button
              type="submit"
              className="rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-medium px-3 py-1.5"
            >
              Add Digest
            </button>
          </form>
        )}

        {digestMsg && <p className="text-xs text-indigo-700">{digestMsg}</p>}

        <div className="space-y-2">
          {(digestsQ.data?.digests ?? []).map((d) => (
            <div
              key={d.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs"
            >
              <div>
                <span className="font-semibold text-slate-800">{d.name}</span>{" "}
                <span className="text-slate-500">
                  ({d.vertical} · {d.channel} → {d.recipient} · <code>{d.cron_expr}</code>)
                </span>
                {d.last_status && (
                  <span className="ml-2 text-slate-500">Last: {d.last_status}</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                {canExport && (
                  <button
                    onClick={() => sendMut.mutate(d.id)}
                    className="inline-flex items-center gap-1 text-indigo-600 hover:underline font-medium"
                  >
                    <Send className="w-3.5 h-3.5" /> Send now
                  </button>
                )}
                <button
                  onClick={() => delMut.mutate(d.id)}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {canAdminUsers && auditQ.data && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Recent Audit Logs</h2>
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-100">
                  <th className="py-2">Time</th>
                  <th className="py-2">Action</th>
                  <th className="py-2">Resource</th>
                  <th className="py-2">User ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {auditQ.data.logs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-1.5 text-slate-500">{l.created_at}</td>
                    <td className="py-1.5 font-mono text-indigo-700">{l.action}</td>
                    <td className="py-1.5 text-slate-700">{l.resource}</td>
                    <td className="py-1.5 text-slate-500">{l.user_id ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {catalogQ.data &&
        catalogQ.data.models
          .filter((m) => m.permitted)
          .map((cat) => (
            <div key={cat.model} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-800 mb-1">
                Governed Semantic Metrics — <code className="text-indigo-700">{cat.model}</code>
              </h2>
              <p className="text-xs text-slate-500 mb-3">{cat.description}</p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-500 border-b border-slate-100">
                      <th className="py-2">Metric ID</th>
                      <th className="py-2">Label</th>
                      <th className="py-2">Grain</th>
                      <th className="py-2">Owner</th>
                      <th className="py-2">Business Definition</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-50">
                    {Object.entries(cat.metrics).map(([id, m]) => (
                      <tr key={id}>
                        <td className="py-2 font-mono text-indigo-700">{id}</td>
                        <td className="py-2 font-medium">{m.label}</td>
                        <td className="py-2 text-slate-600">{m.grain}</td>
                        <td className="py-2 text-slate-600">{m.owner}</td>
                        <td className="py-2 text-slate-600">{m.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
    </div>
  );
}
