import { useAuditLogs } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";

export function AuditLogsPage() {
  const logs = useAuditLogs();
  return (
    <div className="space-y-4">
      <div><h2 className="text-2xl font-semibold">Audit Logs</h2>
        <p className="text-sm text-slate-500">Immutable record of actions across the system.</p></div>
      <Card className="p-0">
        {logs.isLoading ? <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr><th className="px-5 py-3">Time</th><th className="px-5 py-3">Actor</th><th className="px-5 py-3">Action</th><th className="px-5 py-3">Entity</th></tr>
              </thead>
              <tbody>
                {logs.data?.items.map((l) => (
                  <tr key={l.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3 text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="px-5 py-3"><Badge tone="slate">{l.actor_type}</Badge></td>
                    <td className="px-5 py-3 font-medium">{l.action}</td>
                    <td className="px-5 py-3 text-slate-500">{l.entity_type ? `${l.entity_type}${l.entity_id ? " #" + l.entity_id : ""}` : "-"}</td>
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
