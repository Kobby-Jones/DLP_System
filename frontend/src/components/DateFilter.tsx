import { CalendarRange } from "lucide-react";
import { cn } from "@/lib/cn";
import type { DateFilterValue, PeriodOption } from "@/lib/types";

/**
 * One filter control, used by every list page.
 *
 * Alerts, incidents, audit logs, devices and reports all answer the same
 * question — "what happened in this window?" — so they share one vocabulary and
 * one control rather than each page inventing its own.
 *
 * Calendar periods are resolved server-side against the viewer's clock: we send
 * the browser's UTC offset so "Today" means today where the person is, not
 * wherever the server happens to be.
 */

const PERIODS: { value: PeriodOption; label: string }[] = [
  { value: "all", label: "All time" },
  { value: "today", label: "Today" },
  { value: "yesterday", label: "Yesterday" },
  { value: "this_week", label: "This week" },
  { value: "this_month", label: "This month" },
  { value: "this_year", label: "This year" },
  { value: "24h", label: "Last 24 hours" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "90d", label: "Last 90 days" },
  { value: "365d", label: "Last 12 months" },
  { value: "custom", label: "Custom range…" },
];

export const tzOffset = () => -new Date().getTimezoneOffset();

/** Midnight at the start of the day *after* `isoDate`, in the viewer's zone. */
function endOfDay(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00`);
  d.setDate(d.getDate() + 1);
  return d.toISOString();
}

/** Turn the control's state into query params the API understands. */
export function dateParams(value: DateFilterValue): Record<string, string | undefined> {
  if (value.period === "custom") {
    return {
      period: "all",
      since: value.since ? new Date(`${value.since}T00:00:00`).toISOString() : undefined,
      // `until` is exclusive server-side, so send the start of the following
      // day — that makes the picker's end date inclusive, which is what people
      // expect when they choose "to 5 March".
      until: value.until ? endOfDay(value.until) : undefined,
      tz_offset: String(tzOffset()),
    };
  }
  return { period: value.period, tz_offset: String(tzOffset()) };
}

export const defaultDateFilter: DateFilterValue = { period: "all" };

const selectClass =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 " +
  "focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 " +
  "dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200";

export function DateFilter({
  value,
  onChange,
  className,
}: {
  value: DateFilterValue;
  onChange: (next: DateFilterValue) => void;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      <CalendarRange className="h-4 w-4 shrink-0 text-slate-400" aria-hidden />
      <label className="sr-only" htmlFor="date-period">Date range</label>
      <select
        id="date-period"
        className={selectClass}
        value={value.period}
        onChange={(e) => onChange({ ...value, period: e.target.value as PeriodOption })}
      >
        {PERIODS.map((p) => (
          <option key={p.value} value={p.value}>{p.label}</option>
        ))}
      </select>

      {value.period === "custom" && (
        <>
          <input
            type="date"
            aria-label="From date"
            className={selectClass}
            value={value.since ?? ""}
            max={value.until || undefined}
            onChange={(e) => onChange({ ...value, since: e.target.value || undefined })}
          />
          <span className="text-sm text-slate-400">to</span>
          <input
            type="date"
            aria-label="To date"
            className={selectClass}
            value={value.until ?? ""}
            min={value.since || undefined}
            onChange={(e) => onChange({ ...value, until: e.target.value || undefined })}
          />
        </>
      )}
    </div>
  );
}
