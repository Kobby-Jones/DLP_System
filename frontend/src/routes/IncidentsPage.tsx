import { useIncidents } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { toneFor } from "@/lib/badges";

export function IncidentsPage() {
  const incidents = useIncidents();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Incidents</h2>
        <p className="text-sm text-slate-500">Grouped high-severity alerts to investigate.</p>
      </div>
      <Card className="p-0">
        {incidents.isLoading ? (
          <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>
        ) : (incidents.data?.items.length ?? 0) === 0 ? (
          <p className="p-6 text-sm text-slate-500">No incidents.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr><th className="px-5 py-3">#</th><th className="px-5 py-3">Title</th><th className="px-5 py-3">Severity</th><th className="px-5 py-3">Status</th><th className="px-5 py-3">Opened</th></tr>
              </thead>
              <tbody>
                {incidents.data?.items.map((i) => (
                  <tr key={i.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3 text-slate-500">{i.id}</td>
                    <td className="px-5 py-3 font-medium">{i.title}</td>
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
