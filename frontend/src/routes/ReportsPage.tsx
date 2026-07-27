import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useSummary } from "@/hooks/queries";
import { downloadExport } from "@/api/reports";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";

const toSeries = (obj: Record<string, number> | undefined) =>
  Object.entries(obj ?? {}).map(([name, value]) => ({ name, value }));

async function saveCsv(dataset: "decisions" | "alerts" | "audit") {
  const blob = await downloadExport(dataset);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${dataset}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export function ReportsPage() {
  const summary = useSummary(30);
  if (summary.isLoading) return <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>;
  const s = summary.data!;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div><h2 className="text-2xl font-semibold">Reports</h2>
          <p className="text-sm text-slate-500">Analytics over the last {s.range_days} days.</p></div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => saveCsv("decisions")}>Export decisions</Button>
          <Button variant="secondary" onClick={() => saveCsv("alerts")}>Export alerts</Button>
          <Button variant="secondary" onClick={() => saveCsv("audit")}>Export audit</Button>
        </div>
      </div>

      <Card>
        <h3 className="mb-4 text-sm font-semibold">Events per day</h3>
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={s.events_per_day}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="date" tick={{ fontSize: 11 }} />
            <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
            <Tooltip />
            <Line type="monotone" dataKey="count" stroke="#2563eb" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="mb-4 text-sm font-semibold">Decisions by response</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={toSeries(s.decisions_by_response)}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="value" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
        <Card>
          <h3 className="mb-4 text-sm font-semibold">Documents by class</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={toSeries(s.classification_by_class)}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-25} textAnchor="end" height={60} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="value" fill="#7c3aed" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>
    </div>
  );
}
