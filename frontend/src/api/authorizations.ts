import { api } from "./client";
import type { Authorization, AuthorizationCreateInput } from "@/lib/types";

export async function listAuthorizations(status?: string): Promise<Authorization[]> {
  return (
    await api.get<Authorization[]>("/authorizations", {
      params: status ? { status_filter: status } : undefined,
    })
  ).data;
}
export async function createAuthorization(input: AuthorizationCreateInput): Promise<Authorization> {
  return (await api.post<Authorization>("/authorizations", input)).data;
}
export async function revokeAuthorization(id: number): Promise<Authorization> {
  return (await api.post<Authorization>(`/authorizations/${id}/revoke`)).data;
}
