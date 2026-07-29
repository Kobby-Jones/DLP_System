import { api } from "./client";
import type { Alert, DateFilterValue, Incident, Page } from "@/lib/types";
import { dateParams } from "@/components/DateFilter";

export async function listAlerts(
  status?: string,
  range?: DateFilterValue,
  severity?: string,
): Promise<Page<Alert>> {
  return (
    await api.get<Page<Alert>>("/alerts", {
      params: {
        status: status || undefined,
        severity: severity || undefined,
        ...(range ? dateParams(range) : {}),
        limit: 100,
      },
    })
  ).data;
}

export async function updateAlert(
  id: number,
  body: { status?: string; assigned_to?: number },
): Promise<Alert> {
  return (await api.patch<Alert>(`/alerts/${id}`, body)).data;
}

export async function listIncidents(
  range?: DateFilterValue,
  status?: string,
): Promise<Page<Incident>> {
  return (
    await api.get<Page<Incident>>("/incidents", {
      params: { status: status || undefined, ...(range ? dateParams(range) : {}), limit: 100 },
    })
  ).data;
}
