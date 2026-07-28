import { api } from "./client";
import type { AccessCheck, AccessWindow, AccessWindowCreateInput } from "@/lib/types";

export async function listAccessWindows(userId?: number): Promise<AccessWindow[]> {
  return (
    await api.get<AccessWindow[]>("/access-windows", {
      params: userId ? { user_id: userId } : undefined,
    })
  ).data;
}
export async function createAccessWindow(input: AccessWindowCreateInput): Promise<AccessWindow> {
  return (await api.post<AccessWindow>("/access-windows", input)).data;
}
export async function setAccessWindowActive(id: number, is_active: boolean): Promise<AccessWindow> {
  return (await api.patch<AccessWindow>(`/access-windows/${id}`, { is_active })).data;
}
export async function deleteAccessWindow(id: number): Promise<void> {
  await api.delete(`/access-windows/${id}`);
}
export async function checkAccess(userId: number): Promise<AccessCheck> {
  return (await api.get<AccessCheck>(`/access-windows/check/${userId}`)).data;
}
