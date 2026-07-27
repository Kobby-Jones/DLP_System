import { api } from "./client";
import type { DashboardStats, LiveEvent, ReportSummary } from "@/lib/types";

export async function getStats(): Promise<DashboardStats> {
  return (await api.get<DashboardStats>("/dashboard/stats")).data;
}
export async function getLiveEvents(limit = 20): Promise<LiveEvent[]> {
  return (await api.get<LiveEvent[]>("/dashboard/live-events", { params: { limit } })).data;
}
export async function getSummary(days = 7): Promise<ReportSummary> {
  return (await api.get<ReportSummary>("/reports/summary", { params: { days } })).data;
}
export function exportUrl(dataset: "decisions" | "alerts" | "audit"): string {
  return `/reports/export?dataset=${dataset}`;
}
export async function downloadExport(dataset: "decisions" | "alerts" | "audit"): Promise<Blob> {
  return (await api.get(exportUrl(dataset), { responseType: "blob" })).data;
}
