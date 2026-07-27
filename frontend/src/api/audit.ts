import { api } from "./client";
import type { AuditLog, Page } from "@/lib/types";

export async function listAuditLogs(action?: string): Promise<Page<AuditLog>> {
  return (await api.get<Page<AuditLog>>("/audit-logs", { params: { action, limit: 100 } })).data;
}
