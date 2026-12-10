"use client";

import { useEffect, useState } from "react";
import { BarChart3, MapPin, ShieldCheck, Activity } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Analytics {
  total_items: number;
  total_lost: number;
  total_found: number;
  total_matches: number;
  verified_matches: number;
  recovered_items: number;
  recovery_rate_pct: number;
  avg_hours_to_recover: number | null;
  flagged_verifications: number;
  top_categories: { category: string; count: number }[];
  hotspots: {
    location: string;
    lat: number;
    lng: number;
    count: number;
    lost: number;
    found: number;
  }[];
}

interface AdminMatch {
  id: string;
  score: number;
  explanation: string;
  status: string;
  lost_item?: { title: string };
  found_item?: { title: string };
}

interface AuditEntry {
  id: string;
  agent_action: string;
  tool_used: string;
  reasoning: string;
  confidence: number | null;
  created_at: string;
}

export default function AdminPage() {
  const { user } = useAuth();
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [matches, setMatches] = useState<AdminMatch[]>([]);
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const [a, m, l] = await Promise.all([
        apiFetch<Analytics>("/admin/analytics"),
        apiFetch<AdminMatch[]>("/admin/matches"),
        apiFetch<AuditEntry[]>("/admin/audit-logs?limit=30"),
      ]);
      setAnalytics(a);
      setMatches(m);
      setLogs(l);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Admin access required");
    }
  };

  useEffect(() => {
    if (user?.role === "admin") load();
  }, [user]);

  const overrideMatch = async (matchId: string, status: string) => {
    await apiFetch(`/admin/matches/${matchId}/override`, {
      method: "POST",
      body: JSON.stringify({ status, note: `Staff override to ${status}` }),
    });
    await load();
  };

  if (!user || user.role !== "admin") {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
        {error || "Admin privileges required. Sign in as admin@findit.ai."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Admin &amp; Staff Command Center</h1>
        <p className="text-sm text-slate-600">
          Recovery analytics, hotspot map, match overrides, and Detective Agent audit trail.
        </p>
      </div>

      {analytics && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Total Reports</p>
              <p className="mt-1 text-2xl font-bold">{analytics.total_items}</p>
              <p className="text-xs text-slate-400">
                {analytics.total_lost} lost • {analytics.total_found} found
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Recovery Rate</p>
              <p className="mt-1 text-2xl font-bold text-emerald-600">
                {analytics.recovery_rate_pct}%
              </p>
              <p className="text-xs text-slate-400">
                {analytics.recovered_items} returned / {analytics.verified_matches} verified
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Avg. Time to Recover</p>
              <p className="mt-1 text-2xl font-bold">
                {analytics.avg_hours_to_recover !== null ? `${analytics.avg_hours_to_recover}h` : "N/A"}
              </p>
              <p className="text-xs text-slate-400">From report to handover</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Flagged / Disputed</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">
                {analytics.flagged_verifications}
              </p>
              <p className="text-xs text-slate-400">Escalated to human review</p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Hotspot Map */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 flex items-center gap-2 text-base font-semibold">
                <MapPin className="h-4 w-4 text-rose-600" />
                Hotspot Locations
              </h2>
              <div className="relative h-56 overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                {analytics.hotspots.map((h, i) => {
                  const x = Math.max(8, Math.min(92, ((h.lng + 122.423) / 0.01) * 100));
                  const y = Math.max(8, Math.min(92, (1 - (h.lat - 37.771) / 0.009) * 100));
                  return (
                    <div
                      key={i}
                      style={{ left: `${x}%`, top: `${y}%` }}
                      className="absolute -translate-x-1/2 -translate-y-1/2"
                      title={`${h.location}: ${h.count} items`}
                    >
                      <div className="flex h-7 w-7 items-center justify-center rounded-full bg-rose-600/85 text-[11px] font-bold text-white shadow ring-2 ring-white">
                        {h.count}
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="mt-3 space-y-1 text-xs text-slate-600">
                {analytics.hotspots.slice(0, 4).map((h, i) => (
                  <div key={i} className="flex justify-between">
                    <span>{h.location}</span>
                    <span className="font-medium">{h.count} reports ({h.lost}L / {h.found}F)</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Top Categories */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 flex items-center gap-2 text-base font-semibold">
                <BarChart3 className="h-4 w-4 text-indigo-600" />
                Top Categories
              </h2>
              <div className="space-y-3">
                {analytics.top_categories.map((c) => {
                  const pct = Math.round((c.count / Math.max(1, analytics.total_items)) * 100);
                  return (
                    <div key={c.category}>
                      <div className="flex justify-between text-xs font-medium">
                        <span className="capitalize">{c.category.replace("_", " ")}</span>
                        <span>{c.count} ({pct}%)</span>
                      </div>
                      <div className="mt-1 h-2 rounded-full bg-slate-100">
                        <div
                          className="h-2 rounded-full bg-indigo-600"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </>
      )}

      {/* Match Override Table */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h2 className="mb-3 flex items-center gap-2 text-base font-semibold">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          Matches &amp; Staff Overrides
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2">Lost ↔ Found</th>
                <th className="py-2">Score</th>
                <th className="py-2">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {matches.map((m) => (
                <tr key={m.id}>
                  <td className="py-2.5 pr-3">
                    <div className="font-medium text-slate-900">
                      {m.lost_item?.title} ↔ {m.found_item?.title}
                    </div>
                    <div className="text-slate-500">{m.explanation}</div>
                  </td>
                  <td className="py-2.5 font-bold text-indigo-600">{m.score}%</td>
                  <td className="py-2.5">{m.status}</td>
                  <td className="py-2.5">
                    <div className="flex flex-wrap gap-1">
                      <button
                        onClick={() => overrideMatch(m.id, "Verified")}
                        className="rounded bg-emerald-600 px-2 py-1 text-[11px] font-semibold text-white"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => overrideMatch(m.id, "Rejected")}
                        className="rounded bg-rose-600 px-2 py-1 text-[11px] font-semibold text-white"
                      >
                        Reject
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Agent Audit Log */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h2 className="mb-3 flex items-center gap-2 text-base font-semibold">
          <Activity className="h-4 w-4 text-indigo-600" />
          Detective Agent Audit Log
        </h2>
        <div className="max-h-72 space-y-2 overflow-y-auto text-xs">
          {logs.map((l) => (
            <div key={l.id} className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
              <div className="flex justify-between font-semibold text-slate-800">
                <span>
                  [{l.tool_used}] {l.agent_action}
                </span>
                <span className="text-slate-400">
                  {new Date(l.created_at).toLocaleString()}
                </span>
              </div>
              <p className="mt-1 text-slate-600">{l.reasoning}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
