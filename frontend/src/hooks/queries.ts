import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listUsers, createUser, deleteUser } from "@/api/users";
import { listRoles } from "@/api/roles";
import type { CreateUserInput } from "@/lib/types";

export function useUsers(limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["users", limit, offset],
    queryFn: () => listUsers(limit, offset),
  });
}

export function useRoles() {
  return useQuery({ queryKey: ["roles"], queryFn: listRoles });
}

export function useCreateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateUserInput) => createUser(input),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useDeleteUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteUser(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}

// ---- Phase 12: dashboard, reports, alerts, incidents, policies, audit ----
import { getStats, getLiveEvents, getSummary } from "@/api/reports";
import { listAlerts, updateAlert, listIncidents } from "@/api/alerts";
import { listPolicies } from "@/api/policies";
import { listAuditLogs } from "@/api/audit";
import type { DateFilterValue, Granularity } from "@/lib/types";

export function useStats() {
  return useQuery({ queryKey: ["stats"], queryFn: getStats });
}
export function useLiveEvents(limit = 15) {
  return useQuery({ queryKey: ["live-events", limit], queryFn: () => getLiveEvents(limit), refetchInterval: 10000 });
}
export function useSummary(range: DateFilterValue, granularity: Granularity = "day") {
  return useQuery({
    queryKey: ["summary", range, granularity],
    queryFn: () => getSummary(range, granularity),
  });
}
export function useAlerts(status?: string, range: DateFilterValue = { period: "all" }, severity?: string) {
  return useQuery({
    queryKey: ["alerts", status, range, severity],
    queryFn: () => listAlerts(status, range, severity),
  });
}
export function useUpdateAlert() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: { status?: string } }) => updateAlert(id, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}
export function useIncidents(range: DateFilterValue = { period: "all" }, status?: string) {
  return useQuery({
    queryKey: ["incidents", range, status],
    queryFn: () => listIncidents(range, status),
  });
}
export function usePolicies() {
  return useQuery({ queryKey: ["policies"], queryFn: listPolicies });
}
export function useAuditLogs(
  action?: string,
  range: DateFilterValue = { period: "all" },
  entityType?: string,
) {
  return useQuery({
    queryKey: ["audit", action, range, entityType],
    queryFn: () => listAuditLogs(action, range, entityType),
  });
}

// ---- Phase 17: model performance + settings ----
import { activateModel, listModels, syncModels } from "@/api/models";
import { listSettings, resetSetting, updateSetting } from "@/api/settings";
import type { SettingValue } from "@/lib/types";

export function useModels() {
  return useQuery({ queryKey: ["models"], queryFn: listModels });
}
export function useSyncModels() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: syncModels,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }),
  });
}
export function useActivateModel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => activateModel(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }),
  });
}
export function useSettings() {
  return useQuery({ queryKey: ["settings"], queryFn: listSettings });
}
export function useUpdateSetting() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ key, value }: { key: string; value: SettingValue }) => updateSetting(key, value),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }),
  });
}
export function useResetSetting() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (key: string) => resetSetting(key),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }),
  });
}

// ---- Phase 18: authorizations ----
import { createAuthorization, listAuthorizations, revokeAuthorization } from "@/api/authorizations";
import type { AuthorizationCreateInput } from "@/lib/types";

export function useAuthorizations(status?: string) {
  return useQuery({
    queryKey: ["authorizations", status],
    queryFn: () => listAuthorizations(status),
  });
}
export function useCreateAuthorization() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AuthorizationCreateInput) => createAuthorization(input),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["authorizations"] }),
  });
}
export function useRevokeAuthorization() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => revokeAuthorization(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["authorizations"] }),
  });
}

// ---- Phase 19: access windows + policy toggle + user reactivation ----
import {
  checkAccess, createAccessWindow, deleteAccessWindow, listAccessWindows, setAccessWindowActive,
} from "@/api/accessWindows";
import type { AccessWindowCreateInput } from "@/lib/types";

export function useAccessWindows(userId?: number) {
  return useQuery({
    queryKey: ["access-windows", userId ?? "all"],
    queryFn: () => listAccessWindows(userId),
    refetchInterval: 60_000,   // keeps "inside/outside now" honest
  });
}
export function useCreateAccessWindow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AccessWindowCreateInput) => createAccessWindow(input),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["access-windows"] }),
  });
}
export function useSetAccessWindowActive() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      setAccessWindowActive(id, is_active),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["access-windows"] }),
  });
}
export function useDeleteAccessWindow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteAccessWindow(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["access-windows"] }),
  });
}
export function useAccessCheck(userId?: number) {
  return useQuery({
    queryKey: ["access-check", userId],
    queryFn: () => checkAccess(userId as number),
    enabled: !!userId,
    refetchInterval: 30_000,
  });
}

import { updatePolicy } from "@/api/policies";

export function useSetPolicyActive() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      updatePolicy(id, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["policies"] }),
  });
}

import { reactivateUser } from "@/api/users";

export function useReactivateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => reactivateUser(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}


// ---- Phase 20: devices ----
import { listDevices, updateDevice } from "@/api/devices";

export function useDevices(
  range: DateFilterValue = { period: "all" },
  status?: string,
  search?: string,
) {
  return useQuery({
    queryKey: ["devices", range, status, search],
    queryFn: () => listDevices(range, status, search),
    // Keeps the online/offline column honest without a manual refresh.
    refetchInterval: 30_000,
  });
}

export function useUpdateDevice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: { status?: string; assigned_user_id?: number | null } }) =>
      updateDevice(id, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["devices"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}
