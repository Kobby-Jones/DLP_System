import { api } from "./client";
import type { DateFilterValue, Device, Page } from "@/lib/types";
import { dateParams } from "@/components/DateFilter";

export async function listDevices(
  range: DateFilterValue,
  status?: string,
  search?: string,
): Promise<Page<Device>> {
  return (
    await api.get<Page<Device>>("/devices", {
      params: { ...dateParams(range), status: status || undefined, search: search || undefined, limit: 200 },
    })
  ).data;
}

export async function updateDevice(
  id: number,
  body: { status?: string; assigned_user_id?: number | null },
): Promise<Device> {
  return (await api.patch<Device>(`/devices/${id}`, body)).data;
}
