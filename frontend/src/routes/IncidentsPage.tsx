import { useState } from "react";
import { useIncidents } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { DateFilter, defaultDateFilter } from "@/components/DateFilter";
import { toneFor } from "@/lib/badges";
import type { DateFilterValue } from "@/lib/types";

const STATUSES = [
  { value: "", label: "All statuses" },
  { value: "open", label: "Open" },
  { value: "investigating", label: "Investigating" },
  { value: "contained", label: "Contained" },
  { value: "closed", label: "Closed" },
];

const selectClass =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 " +
  "focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 " +
  "dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200";

export function IncidentsPage() {
  const [range, setRange] = useState<DateFilterValue>(defaultDateFilter);
  const [status, setStatus] = useState("");
  const incidents = useIncidents(range, status || undefined);
  const items = incidents.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Incidents</h2>
          <p className="text-sm text-slate-500">Grouped high-severity alerts to investigate.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select className={selectClass} aria-label="Filter by status"
            value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <DateFilter value={range} onChange={setRange} />
        </div>
      </div>

      <Card className="p-0">
        {incidents.isLoading ? (
          <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>
        ) : items.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">
            No incidents match these filters. Try a wider date range.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Incident</th>
                  <th className="px-5 py-3">User</th>
                  <th className="px-5 py-3 text-right">Alerts</th>
                  <th className="px-5 py-3">Severity</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Opened</th>
                </tr>
              </thead>
              <tbody>
                {items.map((i) => (
                  <tr key={i.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3">
                      <div className="font-medium">{i.title}</div>
                      {i.assigned_to_name && (
                        <div className="text-xs text-slate-500">assigned to {i.assigned_to_name}</div>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      {i.subject_user_name ?? <span className="text-slate-400">-</span>}
                    </td>
                    <td className="px-5 py-3 text-right tabular-nums text-slate-500">
                      {i.alert_count}
                    </td>
                    <td className="px-5 py-3"><Badge tone={toneFor(i.severity)}>{i.severity}</Badge></td>
                    <td className="px-5 py-3"><Badge tone={toneFor(i.status)}>{i.status}</Badge></td>
                    <td className="px-5 py-3 text-slate-500">{new Date(i.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
