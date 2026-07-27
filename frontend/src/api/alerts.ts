import { api } from "./client";
import type { Alert, Incident, Page } from "@/lib/types";

export async function listAlerts(status?: string): Promise<Page<Alert>> {
  return (await api.get<Page<Alert>>("/alerts", { params: { status, limit: 100 } })).data;
}
export async function updateAlert(id: number, body: { status?: string; assigned_to?: number }): Promise<Alert> {
  return (await api.patch<Alert>(`/alerts/${id}`, body)).data;
}
export async function listIncidents(): Promise<Page<Incident>> {
  return (await api.get<Page<Incident>>("/incidents", { params: { limit: 100 } })).data;
}
