import { api } from "./client";
import type { Setting, SettingValue } from "@/lib/types";

export async function listSettings(): Promise<Setting[]> {
  return (await api.get<Setting[]>("/settings")).data;
}
export async function updateSetting(key: string, value: SettingValue): Promise<Setting> {
  return (await api.put<Setting>(`/settings/${encodeURIComponent(key)}`, { value })).data;
}
export async function resetSetting(key: string): Promise<Setting> {
  return (await api.delete<Setting>(`/settings/${encodeURIComponent(key)}`)).data;
}
