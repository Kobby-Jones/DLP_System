import { useState } from "react";
import { useAlerts, useUpdateAlert } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { toneFor } from "@/lib/badges";

const STATUSES = ["", "open", "acknowledged", "resolved", "dismissed"];

export function AlertsPage() {
  const [status, setStatus] = useState("");
  const alerts = useAlerts(status || undefined);
  const update = useUpdateAlert();

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-semibold">Alerts</h2>
          <p className="text-sm text-slate-500">Policy responses that need attention.</p>
        </div>
        <select
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>{s ? s : "all statuses"}</option>
          ))}
        </select>
      </div>

      <Card className="p-0">
        {alerts.isLoading ? (
          <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>
        ) : (alerts.data?.items.length ?? 0) === 0 ? (
          <p className="p-6 text-sm text-slate-500">No alerts.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Severity</th>
                  <th className="px-5 py-3">Alert</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Incident</th>
                  <th className="px-5 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {alerts.data?.items.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3"><Badge tone={toneFor(a.severity)}>{a.severity}</Badge></td>
                    <td className="px-5 py-3">
                      <div className="font-medium">{a.title}</div>
                      <div className="text-xs text-slate-500">{a.message}</div>
                    </td>
                    <td className="px-5 py-3"><Badge tone={toneFor(a.status)}>{a.status}</Badge></td>
                    <td className="px-5 py-3 text-slate-500">{a.incident_id ? `#${a.incident_id}` : "-"}</td>
                    <td className="px-5 py-3 text-right">
                      {a.status === "open" && (
                        <div className="flex justify-end gap-2">
                          <Button variant="secondary" onClick={() => update.mutate({ id: a.id, body: { status: "acknowledged" } })}>Ack</Button>
                          <Button variant="secondary" onClick={() => update.mutate({ id: a.id, body: { status: "resolved" } })}>Resolve</Button>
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
