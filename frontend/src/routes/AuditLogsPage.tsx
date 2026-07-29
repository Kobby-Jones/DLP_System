import { useState } from "react";
import { useAuditLogs } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { DateFilter, defaultDateFilter } from "@/components/DateFilter";
import type { DateFilterValue } from "@/lib/types";

const ENTITY_TYPES = [
  { value: "", label: "All entities" },
  { value: "user", label: "Users" },
  { value: "device", label: "Devices" },
  { value: "policy", label: "Policies" },
  { value: "alert", label: "Alerts" },
  { value: "incident", label: "Incidents" },
  { value: "model", label: "Models" },
  { value: "authorization", label: "Authorizations" },
];

const selectClass =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 " +
  "focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 " +
  "dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200";

export function AuditLogsPage() {
  const [range, setRange] = useState<DateFilterValue>(defaultDateFilter);
  const [entityType, setEntityType] = useState("");
  const logs = useAuditLogs(undefined, range, entityType || undefined);
  const items = logs.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Audit Logs</h2>
          <p className="text-sm text-slate-500">Immutable record of actions across the system.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select className={selectClass} aria-label="Filter by entity type"
            value={entityType} onChange={(e) => setEntityType(e.target.value)}>
            {ENTITY_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <DateFilter value={range} onChange={setRange} />
        </div>
      </div>

      <Card className="p-0">
        {logs.isLoading ? (
          <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>
        ) : items.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">
            No entries match these filters. Try a wider date range.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Time</th>
                  <th className="px-5 py-3">Actor</th>
                  <th className="px-5 py-3">Action</th>
                  <th className="px-5 py-3">Entity</th>
                </tr>
              </thead>
              <tbody>
                {items.map((l) => (
                  <tr key={l.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3 text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="px-5 py-3">
                      <div className="font-medium">{l.actor_label}</div>
                      <Badge tone="slate">{l.actor_type}</Badge>
                    </td>
                    <td className="px-5 py-3 font-medium">{l.action}</td>
                    <td className="px-5 py-3">
                      {l.entity_label ? (
                        <>
                          <div>{l.entity_label}</div>
                          {l.entity_type && (
                            <div className="text-xs text-slate-500">{l.entity_type}</div>
                          )}
                        </>
                      ) : (
                        <span className="text-slate-400">-</span>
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
