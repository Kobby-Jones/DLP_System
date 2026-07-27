import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, Bell, FileWarning, ScanLine } from "lucide-react";
import { useStats, useLiveEvents } from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { toneFor } from "@/lib/badges";

function Stat({ label, value, icon: Icon }: { label: string; value: number | string; icon: typeof Bell }) {
  return (
    <Card className="flex items-center gap-4">
      <div className="rounded-lg bg-brand-50 p-3 text-brand-600 dark:bg-brand-700/20 dark:text-brand-200"><Icon className="h-6 w-6" /></div>
      <div><p className="text-sm text-slate-500">{label}</p><p className="text-2xl font-semibold">{value}</p></div>
    </Card>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const stats = useStats();
  const live = useLiveEvents(12);

  if (stats.isLoading) return <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>;
  const s = stats.data!;
  const responseData = Object.entries(s.decisions_by_response).map(([name, value]) => ({ name, value }));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Welcome back, {user?.full_name.split(" ")[0]}</h2>
        <p className="text-sm text-slate-500">Live overview of monitoring activity.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Events monitored" value={s.events_total} icon={Activity} />
        <Stat label="Open alerts" value={s.alerts_open} icon={Bell} />
        <Stat label="Open incidents" value={s.incidents_open} icon={FileWarning} />
        <Stat label="Files scanned" value={s.files_scanned} icon={ScanLine} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="mb-4 text-sm font-semibold">Decisions by response</h3>
          {responseData.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-500">No decisions yet.</p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={responseData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#2563eb" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Card>

        <Card className="p-0">
          <h3 className="p-5 pb-2 text-sm font-semibold">Live events</h3>
          <div className="max-h-[240px] overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr><th className="px-5 py-2">Action</th><th className="px-5 py-2">Channel</th><th className="px-5 py-2">Risk</th><th className="px-5 py-2">Response</th></tr>
              </thead>
              <tbody>
                {(live.data ?? []).map((e) => (
                  <tr key={e.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-2">{e.action}</td>
                    <td className="px-5 py-2 text-slate-500">{e.channel}</td>
                    <td className="px-5 py-2">{e.risk_level ? <Badge tone={toneFor(e.risk_level)}>{e.risk_level}</Badge> : "-"}</td>
                    <td className="px-5 py-2">{e.response ? <Badge tone={toneFor(e.response)}>{e.response}</Badge> : "-"}</td>
                  </tr>
                ))}
                {(live.data ?? []).length === 0 && (
                  <tr><td colSpan={4} className="px-5 py-6 text-center text-slate-500">No events yet — run the agent.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
