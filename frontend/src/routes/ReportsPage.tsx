import { useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useSummary } from "@/hooks/queries";
import { downloadExport } from "@/api/reports";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { DateFilter } from "@/components/DateFilter";
import { cn } from "@/lib/cn";
import type { DateFilterValue, Granularity } from "@/lib/types";

const toSeries = (obj: Record<string, number> | undefined) =>
  Object.entries(obj ?? {}).map(([name, value]) => ({ name, value }));

const GRANULARITIES: { value: Granularity; label: string }[] = [
  { value: "day", label: "Daily" },
  { value: "week", label: "Weekly" },
  { value: "month", label: "Monthly" },
];

/** Exports honour the on-screen date range, so the file matches the view. */
async function saveCsv(dataset: "decisions" | "alerts" | "audit", range: DateFilterValue) {
  const blob = await downloadExport(dataset, range);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${dataset}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export function ReportsPage() {
  const [range, setRange] = useState<DateFilterValue>({ period: "30d" });
  const [granularity, setGranularity] = useState<Granularity>("day");
  const summary = useSummary(range, granularity);

  if (summary.isLoading) {
    return <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>;
  }
  const s = summary.data!;
  const seriesTitle =
    granularity === "month" ? "Events per month"
      : granularity === "week" ? "Events per week"
        : "Events per day";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Reports</h2>
          <p className="text-sm text-slate-500">Analytics for {s.range_label}.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <DateFilter value={range} onChange={setRange} />
          <div
            role="group"
            aria-label="Group results by"
            className="inline-flex overflow-hidden rounded-lg border border-slate-300 dark:border-slate-700"
          >
            {GRANULARITIES.map((g) => (
              <button
                key={g.value}
                type="button"
                aria-pressed={granularity === g.value}
                onClick={() => setGranularity(g.value)}
                className={cn(
                  "px-3 py-2 text-sm transition-colors",
                  granularity === g.value
                    ? "bg-brand-600 text-white"
                    : "bg-white text-slate-600 hover:bg-slate-100 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700",
                )}
              >
                {g.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => saveCsv("decisions", range)}>Export decisions</Button>
        <Button variant="secondary" onClick={() => saveCsv("alerts", range)}>Export alerts</Button>
        <Button variant="secondary" onClick={() => saveCsv("audit", range)}>Export audit</Button>
      </div>

      <Card>
        <h3 className="mb-4 text-sm font-semibold">{seriesTitle}</h3>
        {s.events_per_day.length === 0 ? (
          <p className="py-12 text-center text-sm text-slate-500">
            No activity in this range. Try a wider date filter.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={s.events_per_day}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Line type="monotone" dataKey="count" stroke="#2563eb" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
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
