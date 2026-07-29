import { useState } from "react";
import { useAlerts, useUpdateAlert } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { DateFilter, defaultDateFilter } from "@/components/DateFilter";
import { toneFor } from "@/lib/badges";
import type { DateFilterValue } from "@/lib/types";

const STATUSES = [
  { value: "", label: "All statuses" },
  { value: "open", label: "Open" },
  { value: "acknowledged", label: "Acknowledged" },
  { value: "resolved", label: "Resolved" },
  { value: "dismissed", label: "Dismissed" },
];

const SEVERITIES = [
  { value: "", label: "All severities" },
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

const selectClass =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 " +
  "focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 " +
  "dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200";

export function AlertsPage() {
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [range, setRange] = useState<DateFilterValue>(defaultDateFilter);
  const alerts = useAlerts(status || undefined, range, severity || undefined);
  const update = useUpdateAlert();

  const items = alerts.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Alerts</h2>
          <p className="text-sm text-slate-500">Policy responses that need attention.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select className={selectClass} aria-label="Filter by status"
            value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <select className={selectClass} aria-label="Filter by severity"
            value={severity} onChange={(e) => setSeverity(e.target.value)}>
            {SEVERITIES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <DateFilter value={range} onChange={setRange} />
        </div>
      </div>

      <Card className="p-0">
        {alerts.isLoading ? (
          <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>
        ) : items.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">
            No alerts match these filters. Try a wider date range.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Severity</th>
                  <th className="px-5 py-3">Alert</th>
                  <th className="px-5 py-3">User</th>
                  <th className="px-5 py-3">Raised</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Incident</th>
                  <th className="px-5 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3"><Badge tone={toneFor(a.severity)}>{a.severity}</Badge></td>
                    <td className="px-5 py-3">
                      <div className="font-medium">{a.title}</div>
                      <div className="text-xs text-slate-500">{a.message}</div>
                    </td>
                    <td className="px-5 py-3">
                      {a.user_name ?? <span className="text-slate-400">unknown</span>}
                      {a.device_hostname && (
                        <div className="text-xs text-slate-500">on {a.device_hostname}</div>
                      )}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {new Date(a.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3">
                      <Badge tone={toneFor(a.status)}>{a.status}</Badge>
                      {a.assigned_to_name && (
                        <div className="mt-1 text-xs text-slate-500">{a.assigned_to_name}</div>
                      )}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {a.incident_title ?? <span className="text-slate-400">-</span>}
                    </td>
                    <td className="px-5 py-3 text-right">
                      {a.status === "open" && (
                        <div className="flex justify-end gap-2">
                          <Button variant="secondary"
                            onClick={() => update.mutate({ id: a.id, body: { status: "acknowledged" } })}>Ack</Button>
                          <Button variant="secondary"
                            onClick={() => update.mutate({ id: a.id, body: { status: "resolved" } })}>Resolve</Button>
                        </div>
                      )}
                    </td>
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
