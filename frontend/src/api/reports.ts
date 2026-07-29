import { api } from "./client";
import type {
  DashboardStats, DateFilterValue, Granularity, LiveEvent, ReportSummary,
} from "@/lib/types";
import { dateParams } from "@/components/DateFilter";

export async function getStats(): Promise<DashboardStats> {
  return (await api.get<DashboardStats>("/dashboard/stats")).data;
}
export async function getLiveEvents(limit = 20): Promise<LiveEvent[]> {
  return (await api.get<LiveEvent[]>("/dashboard/live-events", { params: { limit } })).data;
}
export async function getSummary(
  range: DateFilterValue,
  granularity: Granularity = "day",
): Promise<ReportSummary> {
  return (
    await api.get<ReportSummary>("/reports/summary", {
      params: { ...dateParams(range), granularity },
    })
  ).data;
}

/** CSV export honours the same date range as the on-screen report. */
export async function downloadExport(
  dataset: "decisions" | "alerts" | "audit",
  range: DateFilterValue,
): Promise<Blob> {
  return (
    await api.get("/reports/export", {
      params: { dataset, ...dateParams(range) },
      responseType: "blob",
    })
  ).data;
}
